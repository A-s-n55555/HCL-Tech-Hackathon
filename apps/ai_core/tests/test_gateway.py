"""I-20 chat_json: schema validation, one retry with the error, deadline, provider selection."""
import json
from unittest import mock

import pytest
from django.core.management import call_command

from apps.ai_core import llm
from apps.ai_core.errors import LLMInvalidOutput, LLMUnavailable
from apps.ai_core.providers import FakeProvider, minimal_instance, register_fake_handler

SCHEMA = {"title": "TestThing", "type": "object", "additionalProperties": False,
          "required": ["n"], "properties": {"n": {"type": "integer", "minimum": 1}}}


class Scripted:
    """Provider that returns the scripted raw outputs in order and records the messages it saw."""

    chat_model = "scripted"

    def __init__(self, *outputs):
        self.outputs = list(outputs)
        self.calls = []

    def chat(self, messages, schema, *, timeout, temperature):
        self.calls.append({"messages": messages, "timeout": timeout, "temperature": temperature})
        out = self.outputs.pop(0)
        if isinstance(out, Exception):
            raise out
        return out


def test_valid_first_time():
    provider = Scripted('{"n": 3}')
    with mock.patch.object(llm, "get_provider", return_value=provider):
        assert llm.chat_json("sys", "user", SCHEMA) == {"n": 3}
    assert len(provider.calls) == 1 and provider.calls[0]["temperature"] == 0


def test_retry_then_valid_sends_the_error_back():
    provider = Scripted('{"n": 0}', '{"n": 2}')
    with mock.patch.object(llm, "get_provider", return_value=provider):
        assert llm.chat_json("sys", "user", SCHEMA) == {"n": 2}
    retry = provider.calls[1]["messages"]
    assert retry[-2] == {"role": "assistant", "content": '{"n": 0}'}
    assert "n: 0 is less than the minimum of 1" in retry[-1]["content"]


def test_chat_json_retry_then_invalid():
    provider = Scripted("not json", '{"n": "x"}')
    with mock.patch.object(llm, "get_provider", return_value=provider):
        with pytest.raises(LLMInvalidOutput):
            llm.chat_json("sys", "user", SCHEMA)
    assert len(provider.calls) == 2


def test_extra_keys_are_rejected():
    provider = Scripted('{"n": 1, "price": 5}', '{"n": 1, "price": 5}')
    with mock.patch.object(llm, "get_provider", return_value=provider):
        with pytest.raises(LLMInvalidOutput):
            llm.chat_json("sys", "user", SCHEMA)


def test_unavailable_is_not_retried():
    provider = Scripted(LLMUnavailable("LLM_TIMEOUT"), '{"n": 1}')
    with mock.patch.object(llm, "get_provider", return_value=provider):
        with pytest.raises(LLMUnavailable) as exc:
            llm.chat_json("sys", "user", SCHEMA)
    assert exc.value.reason == "LLM_TIMEOUT" and len(provider.calls) == 1


def test_deadline_shared_by_both_attempts():
    provider = Scripted('{"n": 0}', '{"n": 1}')
    clock = iter([100.0, 100.0, 109.8])  # start, first attempt, retry with 0.2 s left of a 10 s budget
    with mock.patch.object(llm, "get_provider", return_value=provider), \
            mock.patch.object(llm.time, "monotonic", side_effect=lambda: next(clock)):
        with pytest.raises(LLMUnavailable):
            llm.chat_json("sys", "user", SCHEMA, timeout=10)
    assert provider.calls[0]["timeout"] == pytest.approx(10)


def test_provider_from_settings(settings):
    settings.AI = {**settings.AI, "PROVIDER": "ollama", "CHAT_MODEL": "qwen2.5-coder:3b"}
    provider = llm.get_provider()
    assert provider.name == "ollama" and llm.chat_model_name() == "qwen2.5-coder:3b"
    settings.AI = {**settings.AI, "PROVIDER": "fake"}
    assert isinstance(llm.get_provider(), FakeProvider)
    settings.AI = {**settings.AI, "PROVIDER": "nope"}
    with pytest.raises(LLMUnavailable):
        llm.get_provider()


def test_fake_uses_registered_handler_else_minimal_instance():
    register_fake_handler("TestThing", lambda messages, schema: {"n": 7})
    assert llm.chat_json("s", "u", SCHEMA) == {"n": 7}
    answer = {"title": "Unregistered", "type": "object", "required": ["answer", "citedChunks", "answerFound"],
              "properties": {"answer": {"type": "string"}, "citedChunks": {"type": "array"},
                             "answerFound": {"type": "boolean"}}}
    assert llm.chat_json("s", "u", answer) == {"answer": "", "citedChunks": [], "answerFound": False}


def test_minimal_instance_types():
    assert minimal_instance({"type": ["integer", "null"]}) is None
    assert minimal_instance({"enum": ["LAPTOP", "MONITOR"]}) == "LAPTOP"
    assert minimal_instance({"type": "integer", "minimum": 1}) == 1


def test_ai_warmup_with_fake(capsys):
    call_command("ai_warmup")
    out = capsys.readouterr().out
    assert "chat model fake ready" in out and "768 dims" in out


def test_ai_warmup_fails_cleanly(settings):
    settings.AI = {**settings.AI, "PROVIDER": "ollama", "OLLAMA_BASE_URL": "http://127.0.0.1:9"}
    from django.core.management import CommandError
    with pytest.raises(CommandError, match="AI warm-up failed"):
        call_command("ai_warmup")
