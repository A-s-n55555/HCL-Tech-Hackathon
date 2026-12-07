"""AI-B grounded answering: ask_question() (I-40). Owner: M1.

Pipeline (design document 8.4):
  retrieve (filters first) -> threshold (no LLM call below it) -> ANSWER prompt with <evidence> ->
  ANSWER_SCHEMA-validated JSON -> citation mapping -> confidence in code -> number guard ->
  KB_RESPONSE_SCHEMA validation -> log.

ask_question never raises to the view: model failures fall back to retrieved excerpts (LOW,
follow-up offered), and any unexpected error returns a safe LOW response.
"""
import logging
import re
import time

from django.conf import settings
from jsonschema import ValidationError as SchemaError
from jsonschema import validate

from . import gateway
from .prompts import render_system_prompt, render_user_prompt
from .retrieval import RetrievalResult, min_threshold, retrieve
from .schemas import ANSWER_SCHEMA, KB_RESPONSE_SCHEMA

log = logging.getLogger(__name__)

MODULE = "AI_B"
MAX_QUESTION_CHARS = 500
NUMBER_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")
NOT_FOUND_TEXT = (
    "The approved ProcureHub documents do not answer this question, so I will not guess. "
    "Would you like me to send it to your account manager?"
)
UNAVAILABLE_TEXT = (
    "The assistant cannot write an answer right now. These passages from approved documents look most relevant:"
)


def _ms(started: float) -> int:
    return int((time.monotonic() - started) * 1000)


def _source(sc) -> dict:
    doc = sc.chunk.document
    return {
        "document": doc.title,
        "section": sc.chunk.section,
        "version": doc.version,
        "docType": doc.doc_type,
        "score": round(max(-1.0, min(1.0, float(sc.score))), 2),
    }


def _dedup_sources(scored) -> list[dict]:
    seen, out = set(), []
    for sc in scored:
        key = (sc.chunk.document_id, sc.chunk.section)
        if key not in seen:
            seen.add(key)
            out.append(_source(sc))
    return out


def _numbers(text: str) -> set[str]:
    return {n.replace(",", "").rstrip(".") for n in NUMBER_RE.findall(text or "")}


def ungrounded_numbers(answer: str, evidence_texts: list[str], question: str) -> set[str]:
    """Numbers in the answer that appear in neither the cited evidence nor the question."""
    allowed = _numbers(question)
    for text in evidence_texts:
        allowed |= _numbers(text)
    return {n for n in _numbers(answer) if len(n.split(".")[0]) > 1 and n not in allowed}


def _not_found(result: RetrievalResult, started, *, model=None, reason=None) -> dict:
    meta = {"fallback": False, "model": model, "retrieval": result.mode, "bestScore": round(result.best_score, 2),
            "latencyMs": _ms(started)}
    if reason:
        meta["reason"] = reason
    return {"interactionId": None, "answer": NOT_FOUND_TEXT, "confidence": "LOW", "sources": [],
            "followUpRequired": True, "meta": meta}


def _excerpts(result: RetrievalResult, started, reason: str) -> dict:
    """Model down or output unusable: show the top passages verbatim (never invented text)."""
    top = result.chunks[:3]
    lines = [UNAVAILABLE_TEXT]
    for sc in top:
        excerpt = sc.chunk.text.strip().replace("\n", " ")
        if len(excerpt) > 240:
            excerpt = excerpt[:237].rsplit(" ", 1)[0] + "..."
        lines.append(f"• {sc.chunk.document.title}, {sc.chunk.section} (v{sc.chunk.document.version}): {excerpt}")
    return {
        "interactionId": None,
        "answer": "\n".join(lines),
        "confidence": "LOW",
        "sources": _dedup_sources(top),
        "followUpRequired": True,
        "meta": {"fallback": True, "model": None, "retrieval": result.mode,
                 "bestScore": round(result.best_score, 2), "latencyMs": _ms(started), "reason": reason},
    }


def _safe_error(started) -> dict:
    return {"interactionId": None,
            "answer": "Sorry, the knowledge assistant is unavailable right now. Please try again or ask your account manager.",
            "confidence": "LOW", "sources": [], "followUpRequired": True,
            "meta": {"fallback": True, "model": None, "retrieval": "none", "latencyMs": _ms(started),
                     "reason": "INTERNAL_ERROR"}}


def _answer(user, question, history, filters, started) -> dict:
    ai = settings.AI
    result = retrieve(user, question, filters=filters, history=history)
    if not result.chunks or result.best_score < min_threshold(result.mode):
        return _not_found(result, started)  # honest not-found without calling the LLM

    evidence = result.chunks
    org = getattr(user, "organization", None)
    try:
        out = gateway.chat_json(
            render_system_prompt(getattr(org, "legal_name", None)),
            render_user_prompt(evidence, question, history),
            ANSWER_SCHEMA(len(evidence)),
            timeout=ai["TIMEOUT_SECONDS"],
        )
        validate(out, ANSWER_SCHEMA(len(evidence)))  # defence in depth: never trust the gateway blindly
    except gateway.LLMUnavailable:
        return _excerpts(result, started, "LLM_UNAVAILABLE")
    except (gateway.LLMInvalidOutput, SchemaError, TypeError):
        return _excerpts(result, started, "LLM_INVALID_OUTPUT")

    model = gateway.chat_model_name()
    cited_ids = []
    for i in out.get("citedChunks", []):
        if isinstance(i, int) and 1 <= i <= len(evidence) and i not in cited_ids:
            cited_ids.append(i)
    answer = (out.get("answer") or "").strip()
    if not out.get("answerFound") or not cited_ids or not answer:
        return _not_found(result, started, model=model)

    cited = [evidence[i - 1] for i in cited_ids]
    bad = ungrounded_numbers(answer, [sc.chunk.text for sc in cited], question)
    if bad:
        log.warning("AI-B answer contained numbers not in the evidence: %s", sorted(bad))
        return _excerpts(result, started, "UNGROUNDED_NUMBERS")

    best_cited = max(sc.score for sc in cited)
    high = result.mode == "vector" and best_cited >= ai["RAG_HIGH_THRESHOLD"]
    return {
        "interactionId": None,
        "answer": answer,
        "confidence": "HIGH" if high else "MEDIUM",
        "sources": _dedup_sources(cited),
        "followUpRequired": not high,
        "meta": {"fallback": False, "model": model, "retrieval": result.mode,
                 "bestScore": round(result.best_score, 2), "latencyMs": _ms(started)},
    }


def ask_question(user, question: str, *, history=(), filters: dict | None = None) -> dict:
    """Answer from approved documents only. Returns a KB_RESPONSE_SCHEMA dict; never raises."""
    started = time.monotonic()
    question = (question or "").strip()[:MAX_QUESTION_CHARS]
    history = [str(h)[:MAX_QUESTION_CHARS] for h in (history or []) if h][-2:]
    try:
        response = _answer(user, question, history, filters or {}, started)
        validate(response, KB_RESPONSE_SCHEMA)
    except Exception:  # noqa: BLE001 - the view must always get a safe response
        log.exception("ask_question failed")
        response = _safe_error(started)

    response["meta"]["latencyMs"] = _ms(started)
    response["interactionId"] = gateway.log_interaction(
        user, MODULE, gateway.mask_pii(question), response,
        sources=response["sources"], confidence=response["confidence"],
        latency_ms=response["meta"]["latencyMs"], status=interaction_status(response),
        model_name=response["meta"].get("model") or "",
    )
    return response


def interaction_status(response) -> str:
    """AiInteraction.Status: ERROR (internal failure), FALLBACK (model down/invalid) or OK (answered or honest not-found)."""
    meta = response["meta"]
    if meta.get("reason") == "INTERNAL_ERROR":
        return "ERROR"
    return "FALLBACK" if meta["fallback"] else "OK"
