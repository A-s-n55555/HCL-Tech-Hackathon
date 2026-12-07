from django.contrib import admin

from .models import AiInteraction


@admin.register(AiInteraction)
class AiInteractionAdmin(admin.ModelAdmin):
    """Read-only: the AI audit log is written only by log_interaction()."""

    list_display = ("id", "module", "status", "organization", "user", "latency_ms", "model_name", "created_at")
    list_filter = ("module", "status")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
