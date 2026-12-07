"""AI-B ingestion: front matter, PDF text, chunk_by_heading, embed and store. Owner: M1.

    ingest_file(path) -> KnowledgeDocument      (skips unchanged files by sha256)
    ingest_directory(path) -> list[IngestResult]

Markdown files carry their metadata in YAML-style front matter; a PDF carries it in a sidecar
<name>.meta file with the same keys. A document naming a company that does not exist is refused
(fail closed): it must never become visible to every company by accident.
"""
import datetime as dt
import hashlib
import logging
import re
from dataclasses import dataclass
from pathlib import Path

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.core.models import Organization

from . import gateway
from .models import DocumentChunk, KnowledgeDocument

log = logging.getLogger(__name__)

REQUIRED_KEYS = ("doc_key", "title", "doc_type", "version", "effective_from")
# Lines that address an AI instead of a reader are removed at ingestion (prompt-injection control).
SUSPICIOUS_RE = re.compile(
    r"(ignore\s+(all\s+|any\s+)?(the\s+)?(previous|prior|above|earlier)\s+(instructions|rules|prompts?)"
    r"|disregard\s+(all\s+|the\s+)?(previous|prior|above)\s+"
    r"|you\s+are\s+now\s+(in\s+)?\w+"
    r"|system\s+prompt|developer\s+mode|admin\s+mode"
    r"|</?\s*(evidence|question|system|assistant|user)\b[^>]*>)",
    re.I,
)
HEADING_RE = re.compile(r"^\s{0,3}(#{1,6})\s+(.+?)\s*#*\s*$")
EMBED_BATCH = 16


class IngestError(Exception):
    pass


@dataclass
class Chunk:
    section: str
    text: str


@dataclass
class IngestResult:
    path: str
    action: str  # created | updated | skipped | failed
    document: KnowledgeDocument | None = None
    error: str = ""


# ---------------------------------------------------------------- metadata

def parse_front_matter(text: str) -> tuple[dict, str]:
    """Split '---\\nkey: value\\n---\\nbody' into (meta, body). No front matter -> ({}, text)."""
    text = text.lstrip("﻿")
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text
    meta = {}
    for i, line in enumerate(lines[1:], start=1):
        if line.strip() == "---":
            return meta, "\n".join(lines[i + 1:]).lstrip("\n")
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        key, sep, value = line.partition(":")
        if not sep:
            raise IngestError(f"Front matter line {i + 1} is not 'key: value': {line!r}")
        meta[key.strip().lower()] = value.strip().strip("'\"")
    raise IngestError("Front matter is not closed with '---'")


def _parse_date(value, key):
    if value in (None, "", "null", "None", "open", "-"):
        return None
    try:
        return dt.date.fromisoformat(str(value))
    except ValueError as exc:
        raise IngestError(f"{key} must be an ISO date (YYYY-MM-DD), got {value!r}") from exc


def normalise_meta(meta: dict) -> dict:
    missing = [k for k in REQUIRED_KEYS if not meta.get(k)]
    if missing:
        raise IngestError(f"Missing metadata: {', '.join(missing)}")
    doc_type = meta["doc_type"].upper()
    if doc_type not in KnowledgeDocument.DocType.values:
        raise IngestError(f"doc_type must be one of {', '.join(KnowledgeDocument.DocType.values)}")
    org_value = (meta.get("organization") or "").strip()
    org_code = None if org_value.upper() in ("", "ALL", "NONE", "NULL", "ALL COMPANIES") else org_value
    audience = [a.strip().upper() for a in re.split(r"[,\s]+", meta.get("audience") or "ALL") if a.strip()]
    effective_from = _parse_date(meta["effective_from"], "effective_from")
    effective_to = _parse_date(meta.get("effective_to"), "effective_to")
    if effective_to and effective_to < effective_from:
        raise IngestError("effective_to is before effective_from")
    return {
        "doc_key": meta["doc_key"].strip(),
        "title": meta["title"].strip(),
        "doc_type": doc_type,
        "version": str(meta["version"]).strip(),
        "effective_from": effective_from,
        "effective_to": effective_to,
        "org_code": org_code,
        "audience": audience or ["ALL"],
    }


# ---------------------------------------------------------------- chunking

def _windows(text: str, max_chars: int, overlap: int) -> list[str]:
    """Split long text into windows of at most max_chars, overlapping by `overlap`, cutting at whitespace."""
    text = text.strip()
    if len(text) <= max_chars:
        return [text] if text else []
    pieces, start = [], 0
    while start < len(text):
        end = min(start + max_chars, len(text))
        if end < len(text):
            cut = max(text.rfind(". ", start, end), text.rfind("\n", start, end))
            if cut <= start + max_chars // 2:
                cut = text.rfind(" ", start, end)
            if cut > start + max_chars // 2:
                end = cut + 1
        pieces.append(text[start:end].strip())
        if end >= len(text):
            break
        next_start = end - overlap
        space = text.find(" ", next_start, end)
        start = space + 1 if space != -1 else next_start
    return [p for p in pieces if p]


def chunk_by_heading(body: str, *, max_chars: int | None = None, overlap: int | None = None,
                     default_section: str = "Overview") -> list[Chunk]:
    """One chunk per heading section; long sections become overlapping windows that keep the heading."""
    max_chars = max_chars or settings.AI["RAG_CHUNK_SIZE"]
    overlap = overlap if overlap is not None else settings.AI["RAG_CHUNK_OVERLAP"]
    sections, current, buf = [], default_section, []
    for line in body.splitlines():
        m = HEADING_RE.match(line)
        if m:
            sections.append((current, "\n".join(buf)))
            current, buf = m.group(2).strip()[:200], []
        else:
            buf.append(line)
    sections.append((current, "\n".join(buf)))
    chunks = []
    for section, text in sections:
        text = re.sub(r"\n{3,}", "\n\n", text).strip()
        for piece in _windows(text, max_chars, overlap):
            chunks.append(Chunk(section=section, text=piece))
    return chunks


def strip_suspicious_lines(body: str) -> tuple[str, int]:
    """Drop lines that look like instructions to the model; return (clean body, lines removed)."""
    kept, removed = [], 0
    for line in body.splitlines():
        if SUSPICIOUS_RE.search(line):
            removed += 1
            log.warning("Removed a suspicious instruction-like line during ingestion: %.80s", line)
        else:
            kept.append(line)
    return "\n".join(kept), removed


def pdf_to_text(path: Path) -> str:
    """Extract PDF text; short title-like lines followed by text become Markdown headings."""
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    raw = "\n".join((page.extract_text() or "") for page in reader.pages)
    lines = [ln.rstrip() for ln in raw.splitlines()]
    out = []
    for i, line in enumerate(lines):
        stripped = line.strip()
        nxt = next((ln.strip() for ln in lines[i + 1:] if ln.strip()), "")
        looks_like_heading = (
            stripped and not HEADING_RE.match(stripped) and len(stripped) <= 60 and stripped[0].isupper()
            and not stripped.endswith((".", ",", ";", ":")) and len(nxt) > len(stripped)
            and not re.match(r"^[-*•\d]", stripped)
        )
        out.append(f"# {stripped}" if looks_like_heading else line)
    return "\n".join(out)


# ---------------------------------------------------------------- ingestion

def _read_source(path: Path) -> tuple[dict, str, bytes]:
    data = path.read_bytes()
    if path.suffix.lower() == ".pdf":
        meta_path = path.with_suffix(".meta")
        if not meta_path.exists():
            raise IngestError(f"PDF {path.name} needs a sidecar {meta_path.name} with its metadata")
        meta_text = meta_path.read_text(encoding="utf-8")
        meta, _ = parse_front_matter(meta_text if meta_text.lstrip().startswith("---") else f"---\n{meta_text}\n---\n")
        return meta, pdf_to_text(path), data + meta_path.read_bytes()
    text = data.decode("utf-8")
    meta, body = parse_front_matter(text)
    if not meta:
        raise IngestError(f"{path.name} has no front matter")
    return meta, body, data


def _embed_chunks(chunks: list[Chunk]) -> tuple[list[list[float] | None], str, str]:
    """Embed 'section + text' per chunk; on failure keep None so BM25 is used instead."""
    vectors: list[list[float] | None] = []
    try:
        for i in range(0, len(chunks), EMBED_BATCH):
            batch = chunks[i:i + EMBED_BATCH]
            vectors.extend(gateway.embed([f"{c.section}\n{c.text}" for c in batch], kind="document"))
        if len(vectors) != len(chunks):
            raise gateway.LLMInvalidOutput("embedding count mismatch")
        return vectors, gateway.embed_model_name(), ""
    except (gateway.LLMUnavailable, gateway.LLMInvalidOutput) as exc:
        log.warning("Embeddings unavailable (%s); chunks stored for BM25 only", exc)
        return [None] * len(chunks), "", "Embeddings unavailable; BM25 retrieval only"


def ingest_file(path, *, force: bool = False) -> KnowledgeDocument:
    """Parse, chunk, embed and store one document version. Unchanged files (same sha256) are skipped."""
    return ingest_file_with_action(path, force=force).document


def ingest_file_with_action(path, *, force: bool = False) -> IngestResult:
    path = Path(path)
    meta_raw, body, raw_bytes = _read_source(path)
    meta = normalise_meta(meta_raw)
    sha = hashlib.sha256(raw_bytes).hexdigest()

    organization = None
    if meta["org_code"]:
        organization = Organization.objects.filter(org_code=meta["org_code"]).first()
        if organization is None:
            raise IngestError(f"Organization {meta['org_code']} does not exist; document refused")

    existing = KnowledgeDocument.objects.filter(doc_key=meta["doc_key"], version=meta["version"]).first()
    if existing and existing.sha256 == sha and existing.status == KnowledgeDocument.Status.INDEXED and not force:
        return IngestResult(str(path), "skipped", existing)

    body, removed = strip_suspicious_lines(body)
    chunks = chunk_by_heading(body, default_section=meta["title"])
    if not chunks:
        raise IngestError(f"{path.name} has no text to index")
    vectors, embed_model, note = _embed_chunks(chunks)
    if removed:
        note = "; ".join(filter(None, [f"{removed} instruction-like line(s) removed", note]))

    with transaction.atomic():
        doc = existing or KnowledgeDocument(doc_key=meta["doc_key"], version=meta["version"])
        doc.title = meta["title"]
        doc.doc_type = meta["doc_type"]
        doc.effective_from = meta["effective_from"]
        doc.effective_to = meta["effective_to"]
        doc.organization = organization
        doc.audience = meta["audience"]
        doc.source_file = path.name[:200]
        doc.sha256 = sha
        doc.status = KnowledgeDocument.Status.INDEXED
        doc.chunk_count = len(chunks)
        doc.indexed_at = timezone.now()
        doc.error = note
        doc.save()
        doc.chunks.all().delete()
        DocumentChunk.objects.bulk_create([
            DocumentChunk(document=doc, ordinal=i, section=c.section, text=c.text, embedding=v, embed_model=embed_model)
            for i, (c, v) in enumerate(zip(chunks, vectors), start=1)
        ])
    return IngestResult(str(path), "updated" if existing else "created", doc)


def ingest_directory(directory, *, force: bool = False) -> list[IngestResult]:
    directory = Path(directory)
    if not directory.is_dir():
        raise IngestError(f"{directory} is not a directory")
    results = []
    for path in sorted(directory.iterdir()):
        if path.suffix.lower() not in (".md", ".markdown", ".pdf") or path.name.lower() == "readme.md":
            continue
        try:
            results.append(ingest_file_with_action(path, force=force))
        except (IngestError, OSError, UnicodeDecodeError) as exc:
            log.error("Ingest failed for %s: %s", path.name, exc)
            results.append(IngestResult(str(path), "failed", None, str(exc)))
    return results
