"""AI audit log (owner M2): one row per AI-A or AI-B answer, written only through log_interaction()."""
from django.conf import settings
from django.db import models


class AiInteraction(models.Model):
    class Module(models.TextChoices):
        AI_A = "AI_A", "Buying assistant"
        AI_B = "AI_B", "Knowledge assistant"

    class Status(models.TextChoices):
        OK = "OK"
        FALLBACK = "FALLBACK"
        ERROR = "ERROR"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    organization = models.ForeignKey("core.Organization", null=True, blank=True, on_delete=models.SET_NULL)
    module = models.CharField(max_length=4, choices=Module.choices)
    question_masked = models.TextField()
    response_json = models.JSONField()
    sources = models.JSONField(default=list, blank=True)
    confidence = models.CharField(max_length=6, blank=True)
    latency_ms = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=8, choices=Status.choices)
    model_name = models.CharField(max_length=60, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["organization", "module", "created_at"], name="aiinteraction_org_mod_time")]

    def __str__(self):
        return f"{self.module} #{self.pk} {self.status}"
