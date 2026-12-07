"""python manage.py ai_warmup: load the chat and embedding models so the first demo request is fast."""
import time

from django.core.management import BaseCommand, CommandError

from apps.ai_core.llm import LLMError, chat_json, chat_model_name, embed

PING_SCHEMA = {"title": "Ping", "type": "object", "additionalProperties": False,
               "required": ["ok"], "properties": {"ok": {"type": "boolean"}}}


class Command(BaseCommand):
    help = "Send one chat and one embedding request to load both models."

    def handle(self, *args, **options):
        try:
            start = time.monotonic()
            chat_json("Reply with JSON.", 'Return {"ok": true}.', PING_SCHEMA, timeout=120)
            chat_s = time.monotonic() - start
            start = time.monotonic()
            vectors = embed(["warm-up"], kind="query")
            embed_s = time.monotonic() - start
        except LLMError as exc:
            raise CommandError(f"AI warm-up failed: {exc}") from exc
        self.stdout.write(self.style.SUCCESS(
            f"chat model {chat_model_name()} ready in {chat_s:.1f} s; "
            f"embeddings ({len(vectors[0])} dims) ready in {embed_s:.1f} s"))
