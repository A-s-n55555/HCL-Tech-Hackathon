"""
Model providers behind the gateway (owner M2).

OllamaProvider talks to the Ollama REST API (/api/chat with a JSON-schema `format`, /api/embed).
FakeProvider needs no model: canned JSON per schema title (apps register handlers, e.g. the assistant
registers its regex extractor for "Need") and deterministic 768-d hashing embeddings, so tests and
laptops without a model run the same code path.
"""
import hashlib
import json
import math
import re

import requests

from .errors import LLMUnavailable

EMBED_DIM = 768


class OllamaProvider:
    name = "ollama"

    def __init__(self, base_url, chat_model, embed_model):
        self.base_url = base_url.rstrip("/")
        self.chat_model = chat_model
        self.embed_model = embed_model

    def _post(self, path, payload, timeout):
        try:
            response = requests.post(f"{self.base_url}{path}", json=payload, timeout=timeout)
        except requests.Timeout as exc:
            raise LLMUnavailable("LLM_TIMEOUT", str(exc)) from exc
        except requests.RequestException as exc:
            raise LLMUnavailable("LLM_DOWN", str(exc)) from exc
        if response.status_code != 200:
            raise LLMUnavailable("LLM_HTTP_ERROR", f"{path} returned {response.status_code}: {response.text[:200]}")
        try:
            return response.json()
        except ValueError as exc:
            raise LLMUnavailable("LLM_HTTP_ERROR", "Ollama returned a non-JSON body") from exc

    def chat(self, messages, schema, *, timeout, temperature):
        body = self._post("/api/chat", {
            "model": self.chat_model,
            "messages": messages,
            "format": schema,
            "stream": False,
            "options": {"temperature": temperature, "num_ctx": 4096},
        }, timeout)
        return (body.get("message") or {}).get("content", "")

    def embed(self, texts, *, timeout):
        body = self._post("/api/embed", {"model": self.embed_model, "input": list(texts)}, timeout)
        vectors = body.get("embeddings")
        if not isinstance(vectors, list) or len(vectors) != len(texts):
            raise LLMUnavailable("LLM_HTTP_ERROR", "Unexpected /api/embed response")
        return vectors


# ---------------------------------------------------------------- fake provider
_FAKE_HANDLERS = {}


def register_fake_handler(schema_title, handler):
    """handler(messages, schema) -> dict. Used by FakeProvider for schemas with that title."""
    _FAKE_HANDLERS[schema_title] = handler


def minimal_instance(schema):
    """Smallest value that satisfies a (simple) JSON schema: used when no handler is registered."""
    if "enum" in schema:
        return schema["enum"][0] if schema["enum"] else None
    kind = schema.get("type")
    if isinstance(kind, list):
        if "null" in kind:
            return None
        kind = kind[0]
    if kind == "object":
        props = schema.get("properties", {})
        return {key: minimal_instance(props.get(key, {})) for key in schema.get("required", [])}
    if kind == "array":
        return []
    if kind == "string":
        return ""
    if kind in ("integer", "number"):
        return schema.get("minimum", 0)
    if kind == "boolean":
        return False
    return None


_PREFIX = re.compile(r"^(search_document|search_query):\s*")
_TOKEN = re.compile(r"[a-z0-9]+")


def hashing_embedding(text, dim=EMBED_DIM):
    """Deterministic bag-of-words vector (feature hashing), L2-normalised."""
    vec = [0.0] * dim
    for token in _TOKEN.findall(_PREFIX.sub("", text).lower()):
        digest = hashlib.md5(token.encode()).digest()
        index = int.from_bytes(digest[:4], "little") % dim
        vec[index] += 1.0 if digest[4] & 1 else -1.0
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


class FakeProvider:
    name = "fake"
    chat_model = "fake"
    embed_model = "fake-hashing-768"

    def chat(self, messages, schema, *, timeout, temperature):
        handler = _FAKE_HANDLERS.get(schema.get("title"))
        data = handler(messages, schema) if handler else minimal_instance(schema)
        return json.dumps(data)

    def embed(self, texts, *, timeout):
        return [hashing_embedding(t) for t in texts]
