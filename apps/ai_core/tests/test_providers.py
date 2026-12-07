"""OllamaProvider request format and error mapping; fake hashing embeddings; embed() prefixes."""
import math
from unittest import mock

import pytest
import requests

from apps.ai_core import llm
from apps.ai_core.errors import LLMUnavailable
from apps.ai_core.providers import EMBED_DIM, OllamaProvider, hashing_embedding


def ollama():
    return OllamaProvider("http://ollama:11434/", "qwen2.5-coder:3b", "nomic-embed-text")


def fake_response(status=200, body=None):
    response = mock.Mock(status_code=status, text="err")
    response.json.return_value = body
    return response


def test_chat_request_uses_schema_format_and_deterministic_options():
    schema = {"type": "object"}
    with mock.patch.object(requests, "post", return_value=fake_response(body={"message": {"content": "{}"}})) as post:
        assert ollama().chat([{"role": "user", "content": "hi"}], schema, timeout=7, temperature=0) == "{}"
    url, kwargs = post.call_args.args[0], post.call_args.kwargs
    assert url == "http://ollama:11434/api/chat" and kwargs["timeout"] == 7
    assert kwargs["json"]["format"] == schema and kwargs["json"]["stream"] is False
    assert kwargs["json"]["options"] == {"temperature": 0, "num_ctx": 4096}
    assert kwargs["json"]["model"] == "qwen2.5-coder:3b"


@pytest.mark.parametrize("error, reason", [
    (requests.Timeout("slow"), "LLM_TIMEOUT"),
    (requests.ConnectionError("refused"), "LLM_DOWN"),
])
def test_timeout_raises_unavailable(error, reason):
    with mock.patch.object(requests, "post", side_effect=error):
        with pytest.raises(LLMUnavailable) as exc:
            ollama().chat([], {}, timeout=1, temperature=0)
    assert exc.value.reason == reason


def test_http_error_raises_unavailable():
    with mock.patch.object(requests, "post", return_value=fake_response(404, {"error": "model not found"})):
        with pytest.raises(LLMUnavailable) as exc:
            ollama().embed(["x"], timeout=1)
    assert exc.value.reason == "LLM_HTTP_ERROR"


def test_embed_request_and_shape_check():
    with mock.patch.object(requests, "post", return_value=fake_response(body={"embeddings": [[0.1, 0.2]]})) as post:
        assert ollama().embed(["a"], timeout=3) == [[0.1, 0.2]]
    assert post.call_args.kwargs["json"] == {"model": "nomic-embed-text", "input": ["a"]}
    with mock.patch.object(requests, "post", return_value=fake_response(body={"embeddings": []})):
        with pytest.raises(LLMUnavailable):
            ollama().embed(["a"], timeout=3)


def cosine(a, b):
    return sum(x * y for x, y in zip(a, b))


def test_fake_embed_deterministic():
    a, b = hashing_embedding("approval matrix for orders"), hashing_embedding("approval matrix for orders")
    assert a == b and len(a) == EMBED_DIM
    assert math.isclose(math.sqrt(sum(v * v for v in a)), 1.0)
    related = hashing_embedding("who approves orders in the approval matrix")
    unrelated = hashing_embedding("chair warranty years mesh")
    assert cosine(a, related) > cosine(a, unrelated)


def test_embed_adds_nomic_prefixes():
    seen = []

    class Capture:
        def embed(self, texts, *, timeout):
            seen.extend(texts)
            return [[0.0] for _ in texts]

    with mock.patch.object(llm, "get_provider", return_value=Capture()):
        llm.embed(["doc text"])
        llm.embed(["question"], kind="query")
        assert llm.embed([]) == []
    assert seen == ["search_document: doc text", "search_query: question"]
    with pytest.raises(ValueError):
        llm.embed(["x"], kind="other")


def test_fake_embed_ignores_prefix():
    assert llm.embed(["same words"])[0] == llm.embed(["same words"], kind="query")[0]
