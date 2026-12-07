"""Live checks against a real Ollama (pytest -m live, with LLM_PROVIDER=ollama and the models pulled)."""
import pytest

from apps.ai_core.llm import chat_json, embed

pytestmark = pytest.mark.live


@pytest.fixture(autouse=True)
def _real_provider(settings):
    import os

    settings.AI = {**settings.AI, "PROVIDER": "ollama",
                   "OLLAMA_BASE_URL": os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434"),
                   "CHAT_MODEL": os.environ.get("OLLAMA_CHAT_MODEL", "qwen2.5-coder:3b")}


def test_live_chat_json_returns_schema_valid_json():
    schema = {"title": "Count", "type": "object", "additionalProperties": False, "required": ["count"],
              "properties": {"count": {"type": "integer"}}}
    assert chat_json("Return only JSON.", "How many items: pen, pencil, eraser?", schema, timeout=120) == {"count": 3}


def test_live_embed_has_768_dimensions():
    assert len(embed(["approval matrix"], kind="query")[0]) == 768
