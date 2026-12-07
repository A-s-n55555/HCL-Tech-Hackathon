"""Ingestion tests: front matter, chunking, PDF, sha256 skip, fail-closed organization. Owner: M1."""
import pytest

from apps.knowledge import gateway
from apps.knowledge.ingest import (
    IngestError, chunk_by_heading, ingest_directory, ingest_file_with_action, normalise_meta, parse_front_matter,
)
from apps.knowledge.models import DocumentChunk, KnowledgeDocument

from .conftest import KB_DIR, embed_unavailable, hashing_embed, make_pdf


def test_front_matter_parse():
    text = "---\ndoc_key: x-doc\ntitle: ProcureHub Trade Terms: Meridian\ndoc_type: contract\nversion: 2026.1\n" \
           "effective_from: 2026-01-01\neffective_to:\norganization: MI-00418\naudience: BUYER, APPROVER\n---\n# A\nbody"
    meta, body = parse_front_matter(text)
    assert meta["title"] == "ProcureHub Trade Terms: Meridian"  # colon inside the value survives
    assert body.startswith("# A")
    norm = normalise_meta(meta)
    assert norm["doc_type"] == "CONTRACT" and norm["effective_to"] is None
    assert norm["audience"] == ["BUYER", "APPROVER"] and norm["org_code"] == "MI-00418"

    assert parse_front_matter("no front matter") == ({}, "no front matter")
    with pytest.raises(IngestError):
        parse_front_matter("---\ntitle: x\n")  # not closed
    with pytest.raises(IngestError):
        normalise_meta({"doc_key": "a", "title": "b", "doc_type": "MEMO", "version": "1", "effective_from": "2026-01-01"})
    with pytest.raises(IngestError):
        normalise_meta({"doc_key": "a", "title": "b"})  # missing keys


def test_chunk_by_heading():
    body = "Intro line.\n# Approval matrix\nUp to INR 50,000: auto.\n\n## Time limits\n48 hours.\n# Empty\n"
    chunks = chunk_by_heading(body, max_chars=900, overlap=120, default_section="Policy")
    assert [(c.section, c.text) for c in chunks] == [
        ("Policy", "Intro line."), ("Approval matrix", "Up to INR 50,000: auto."), ("Time limits", "48 hours."),
    ]
    long_text = " ".join(f"Sentence number {i} about approvals." for i in range(120))
    pieces = chunk_by_heading("# Long\n" + long_text, max_chars=900, overlap=120)
    assert len(pieces) > 1
    assert all(p.section == "Long" for p in pieces)  # every window keeps its heading
    assert all(len(p.text) <= 900 for p in pieces)
    tail = pieces[0].text[-60:].split(" ", 1)[1]
    assert tail[:30] in pieces[1].text  # overlap between consecutive windows


def test_ingest_real_kb_and_skip_unchanged(demo, monkeypatch):
    monkeypatch.setattr(gateway, "_embed", embed_unavailable)
    results = ingest_directory(KB_DIR)
    assert {r.action for r in results} == {"created"}
    assert KnowledgeDocument.objects.filter(status="INDEXED").count() == len(results) >= 5
    policy = KnowledgeDocument.objects.get(doc_key="meridian-procurement-policy", version="2026.2")
    assert policy.organization.org_code == "MI-00418"
    assert policy.audience == ["BUYER", "APPROVER", "MANAGER"]
    assert "Approval matrix" in set(policy.chunks.values_list("section", flat=True))
    assert policy.error.startswith("Embeddings unavailable")  # BM25-only, still indexed
    assert ingest_directory(KB_DIR)[0].action == "skipped"  # same sha256


def test_ingest_stores_embeddings(demo, monkeypatch, settings):
    settings.AI = {**settings.AI, "PROVIDER": "ollama", "EMBED_MODEL": "test-hash-768"}
    monkeypatch.setattr(gateway, "_embed", hashing_embed)
    result = ingest_file_with_action(KB_DIR / "trade-terms-meridian-2026.1.md")
    chunk = DocumentChunk.objects.filter(document=result.document).first()
    assert len(chunk.embedding) == 768 and chunk.embed_model == "test-hash-768"


def test_unknown_organization_refused(db, tmp_path):
    doc = tmp_path / "x.md"
    doc.write_text("---\ndoc_key: x\ntitle: X\ndoc_type: POLICY\nversion: 1\neffective_from: 2026-01-01\n"
                   "organization: NO-SUCH-ORG\naudience: ALL\n---\n# A\ntext")
    with pytest.raises(IngestError, match="does not exist"):
        ingest_file_with_action(doc)
    assert not KnowledgeDocument.objects.exists()


def test_pdf_with_sidecar_meta(demo, tmp_path, monkeypatch):
    monkeypatch.setattr(gateway, "_embed", embed_unavailable)
    pdf = tmp_path / "vl-14-datasheet-2026.1.pdf"
    make_pdf(pdf, ["VL-14 Datasheet", "Specifications", "16 GB RAM, 512 GB SSD, 3-year on-site warranty.",
                   "Setup steps", "Charge the battery fully before the first use."])
    with pytest.raises(IngestError, match="sidecar"):
        ingest_file_with_action(pdf)
    pdf.with_suffix(".meta").write_text("doc_key: vl-14-datasheet\ntitle: VL-14 Datasheet and Setup Guide\n"
                                        "doc_type: MANUAL\nversion: 2026.1\neffective_from: 2026-01-01\naudience: ALL\n")
    doc = ingest_file_with_action(pdf).document
    assert doc.doc_type == "MANUAL" and doc.organization is None
    text = " ".join(doc.chunks.values_list("text", flat=True))
    assert "512 GB SSD" in text
    assert "Specifications" in set(doc.chunks.values_list("section", flat=True))


def test_ingest_kb_command(demo, monkeypatch, capsys):
    from django.core.management import call_command

    monkeypatch.setattr(gateway, "_embed", embed_unavailable)
    call_command("ingest_kb", str(KB_DIR))
    out = capsys.readouterr().out
    assert "meridian-procurement-policy v2026.2" in out and "0 failed" in out
