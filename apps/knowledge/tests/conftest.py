import hashlib
import math
import re
from pathlib import Path

import pytest
from django.conf import settings

from apps.core.testing import *  # noqa: F401,F403
from apps.knowledge import gateway

FIXTURES = Path(__file__).parent / "fixtures"
KB_DIR = Path(settings.BASE_DIR) / "knowledge_base"


def hashing_embed(texts, *, kind="document"):
    """Deterministic bag-of-words embedding (768-d) for tests; similarity tracks word overlap."""
    from apps.knowledge.retrieval import tokenize

    vectors = []
    for text in texts:
        v = [0.0] * 768
        for tok in tokenize(text):
            h = int(hashlib.md5(tok.encode()).hexdigest(), 16)
            v[h % 768] += 1.0 if (h >> 10) % 2 else -1.0
        norm = math.sqrt(sum(x * x for x in v)) or 1.0
        vectors.append([x / norm for x in v])
    return vectors


def embed_unavailable(texts, *, kind="document"):
    raise gateway.LLMUnavailable("embedding model down")


class FakeChat:
    """Stands in for chat_json: answers from evidence block 1 unless told otherwise; records calls."""

    def __init__(self, answer=None, cited=(1,), found=True, raises=None):
        self.answer, self.cited, self.found, self.raises = answer, list(cited), found, raises
        self.calls = []

    def __call__(self, system, user, schema, *, timeout=None, temperature=0):
        self.calls.append({"system": system, "user": user, "schema": schema})
        if self.raises:
            raise self.raises
        answer = self.answer
        if answer is None:  # echo the first sentence of evidence 1 (always grounded)
            m = re.search(r'<evidence id="1"[^>]*>\n(.*?)\n</evidence>', user, re.S)
            answer = re.split(r"(?<=\.)\s", m.group(1).strip())[0] if m else ""
        return {"answer": answer if self.found else "", "citedChunks": self.cited, "answerFound": self.found}


@pytest.fixture
def fake_chat(monkeypatch):
    def _install(**kwargs):
        chat = FakeChat(**kwargs)
        monkeypatch.setattr(gateway, "_chat_json", chat)
        return chat

    return _install


@pytest.fixture
def kb(demo, monkeypatch):
    """Demo companies + the real knowledge_base/ documents ingested (BM25 mode)."""
    from apps.knowledge.ingest import ingest_directory

    monkeypatch.setattr(gateway, "_embed", embed_unavailable)
    results = ingest_directory(KB_DIR)
    assert all(r.action != "failed" for r in results), [r.error for r in results]
    return demo


@pytest.fixture
def kb_vectors(demo, monkeypatch, settings):
    """Same documents, embedded with the hashing embedder and the 'ollama' provider (vector mode)."""
    from apps.knowledge.ingest import ingest_directory

    settings.AI = {**settings.AI, "PROVIDER": "ollama", "EMBED_MODEL": "test-hash-768"}
    monkeypatch.setattr(gateway, "_embed", hashing_embed)
    ingest_directory(KB_DIR)
    return demo


def make_pdf(path, lines):
    """Write a minimal one-page PDF with the given text lines (Helvetica)."""
    def esc(s):
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    text_ops = "BT /F1 11 Tf 50 780 Td 14 TL " + " ".join(f"({esc(line)}) Tj T*" for line in lines) + " ET"
    stream = text_ops.encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    Path(path).write_bytes(bytes(out))
