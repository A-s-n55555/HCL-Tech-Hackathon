"""App config. Owner: M1."""
from django.apps import AppConfig


class KnowledgeConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.knowledge"
    label = "knowledge"
    verbose_name = "Knowledge assistant"

    def ready(self):
        # LLM_PROVIDER=fake: answer the "Answer" schema by quoting the top evidence block (always grounded).
        try:
            from apps.ai_core.providers import register_fake_handler
        except ImportError:
            return
        from .fake import fake_answer

        register_fake_handler("Answer", fake_answer)
