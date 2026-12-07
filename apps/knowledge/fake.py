"""Offline AI-B behaviour for LLM_PROVIDER=fake (registered for the "Answer" schema). Owner: M1.

The fake model quotes the top evidence block verbatim and cites it, so it is always grounded: every
word and number comes from an approved document. Real wording comes from Ollama.
"""
import re

EVIDENCE_RE = re.compile(r'<evidence id="(\d+)"[^>]*>\n(.*?)\n</evidence>', re.S)
MAX_CHARS = 600


def _quote(text: str) -> str:
    text = " ".join(text.split())
    if len(text) <= MAX_CHARS:
        return text
    cut = text.rfind(". ", 0, MAX_CHARS)
    return text[: cut + 1] if cut > 0 else text[:MAX_CHARS].rsplit(" ", 1)[0]


def fake_answer(messages, schema):
    user = next((m["content"] for m in messages if m["role"] == "user"), "")
    blocks = EVIDENCE_RE.findall(user)
    if not blocks:
        return {"answer": "", "citedChunks": [], "answerFound": False}
    block_id, text = blocks[0]
    return {"answer": _quote(text), "citedChunks": [int(block_id)], "answerFound": True}
