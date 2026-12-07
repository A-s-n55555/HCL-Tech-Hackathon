"""Thin adapter over M2's ai_core gateway (I-20, I-21). Owner: M1.

AI-B imports chat_json / embed / log_interaction from here, never from ai_core directly, so
knowledge keeps working (BM25 retrieval + excerpts) before ai_core is merged or when it is broken.
Tests patch these module attributes.
"""
import logging

log = logging.getLogger(__name__)

try:  # I-20 / I-21 from M2
    from apps.ai_core.llm import LLMInvalidOutput, LLMUnavailable  # type: ignore
    from apps.ai_core.llm import chat_json as _chat_json  # type: ignore
    from apps.ai_core.llm import embed as _embed  # type: ignore

    GATEWAY_AVAILABLE = True
except ImportError:  # ai_core not merged yet: behave as "model unavailable"
    GATEWAY_AVAILABLE = False

    class LLMUnavailable(Exception):  # noqa: N818 - name fixed by the I-20 contract
        """The model could not be reached (timeout, connection, not configured)."""

    class LLMInvalidOutput(Exception):  # noqa: N818
        """The model returned output that failed schema validation after one retry."""

    def _chat_json(system, user, schema, *, timeout=None, temperature=0):
        raise LLMUnavailable("ai_core gateway not installed")

    def _embed(texts, *, kind="document"):
        raise LLMUnavailable("ai_core gateway not installed")


def chat_json(system: str, user: str, schema: dict, *, timeout: float | None = None, temperature: float = 0) -> dict:
    return _chat_json(system, user, schema, timeout=timeout, temperature=temperature)


def embed(texts: list[str], *, kind: str = "document") -> list[list[float]]:
    return _embed(texts, kind=kind)


def mask_pii(text: str) -> str:
    from apps.core.audit import mask_text

    return mask_text(text or "")


def log_interaction(user, module, question, response, *, sources, confidence, latency_ms, status, model_name=""):
    """Store the AI request (masked) via ai_core; returns the interaction id or None.

    `status` must be one of AiInteraction.Status (OK, FALLBACK, ERROR). The insert runs in a savepoint,
    so a logging failure can never poison the request transaction (ATOMIC_REQUESTS) on PostgreSQL.
    """
    try:
        from apps.ai_core.logging import log_interaction as _log  # type: ignore
    except ImportError:
        return None
    from django.db import transaction

    try:
        with transaction.atomic():
            interaction = _log(
                user, module, question, response, sources=sources, confidence=confidence,
                latency_ms=latency_ms, status=status, model_name=model_name or "",
            )
        return getattr(interaction, "pk", None)
    except Exception:  # noqa: BLE001 - logging must never break the answer
        log.exception("log_interaction failed")
        return None


def _provider():
    try:
        from apps.ai_core.llm import get_provider  # type: ignore

        return get_provider()
    except Exception:  # noqa: BLE001 - gateway missing or misconfigured
        return None


def chat_model_name():
    from django.conf import settings

    provider = _provider()
    if provider is not None:
        return provider.chat_model
    return "fake" if settings.AI["PROVIDER"] == "fake" else settings.AI["CHAT_MODEL"]


def embed_model_name():
    """Recorded on every chunk; retrieval uses vectors only when it matches the current model."""
    from django.conf import settings

    provider = _provider()
    if provider is not None and getattr(provider, "embed_model", None):
        return provider.embed_model
    return "fake-hashing-768" if settings.AI["PROVIDER"] == "fake" else settings.AI["EMBED_MODEL"]
