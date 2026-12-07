from django.apps import AppConfig


class AssistantConfig(AppConfig):
    name = "apps.assistant"
    label = "assistant"
    verbose_name = "AI-A buying assistant"

    def ready(self):
        # Offline behaviour for LLM_PROVIDER=fake: the "Need" schema is answered by the regex extractor
        # and "Reasons" by spec-based reasons, so the whole pipeline runs without a model.
        from apps.ai_core.providers import register_fake_handler

        from .fake import fake_need, fake_reasons

        register_fake_handler("Need", fake_need)
        register_fake_handler("Reasons", fake_reasons)
