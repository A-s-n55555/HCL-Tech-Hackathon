"""
LLM gateway shared by AI-A and AI-B (owner M2). Frozen signatures (I-20, I-21):

    chat_json(system, user, schema, *, timeout=None, temperature=0) -> dict
        Validated dict; raises LLMUnavailable (timeout, connection) or LLMInvalidOutput (invalid after 1 retry)
    embed(texts, *, kind='document'|'query') -> list[list[float]]   (768-d, nomic prefixes added here)
    mask_pii(text) -> str
    log_interaction(user, module, question, response, *, sources, confidence, latency_ms, status) -> AiInteraction

The provider is chosen by settings.AI["PROVIDER"]: "ollama" or "fake".
"""
import json
import time

from django.conf import settings
from jsonschema import Draft202012Validator

from .errors import LLMError, LLMInvalidOutput, LLMUnavailable
from .logging import log_interaction
from .masking import mask_pii
from .providers import FakeProvider, OllamaProvider

__all__ = ["chat_json", "embed", "mask_pii", "log_interaction", "get_provider", "chat_model_name",
           "LLMError", "LLMUnavailable", "LLMInvalidOutput"]

EMBED_PREFIX = {"document": "search_document: ", "query": "search_query: "}


def get_provider():
    config = settings.AI
    if config["PROVIDER"] == "ollama":
        return OllamaProvider(config["OLLAMA_BASE_URL"], config["CHAT_MODEL"], config["EMBED_MODEL"])
    if config["PROVIDER"] == "fake":
        return FakeProvider()
    raise LLMUnavailable("LLM_CONFIG", f"Unknown LLM_PROVIDER {config['PROVIDER']!r}")


def chat_model_name():
    """Name reported in meta.model and AiInteraction.model_name."""
    return get_provider().chat_model


def _first_error(validator, data):
    error = min(validator.iter_errors(data), key=lambda e: list(e.absolute_path), default=None)
    if error is None:
        return None
    where = "/".join(str(p) for p in error.absolute_path) or "(root)"
    return f"{where}: {error.message}"


def chat_json(system, user, schema, *, timeout=None, temperature=0):
    provider = get_provider()
    deadline = time.monotonic() + (timeout or settings.AI["TIMEOUT_SECONDS"])
    validator = Draft202012Validator(schema)
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    problem = None
    for _attempt in range(2):  # first try + one retry that is told what was wrong
        remaining = deadline - time.monotonic()
        if remaining < 0.5:
            raise LLMUnavailable("LLM_TIMEOUT", "no time left for another attempt")
        raw = provider.chat(messages, schema, timeout=remaining, temperature=temperature)
        try:
            data = json.loads(raw)
        except (TypeError, ValueError) as exc:
            problem = f"the output was not valid JSON ({exc})"
        else:
            problem = _first_error(validator, data)
            if problem is None:
                return data
        messages = messages + [
            {"role": "assistant", "content": str(raw)[:2000]},
            {"role": "user", "content": f"That answer was invalid: {problem}. Return only JSON that matches the schema."},
        ]
    raise LLMInvalidOutput(problem)


def embed(texts, *, kind="document"):
    if kind not in EMBED_PREFIX:
        raise ValueError("kind must be 'document' or 'query'")
    texts = [EMBED_PREFIX[kind] + t for t in texts]
    if not texts:
        return []
    return get_provider().embed(texts, timeout=settings.AI["TIMEOUT_SECONDS"])
