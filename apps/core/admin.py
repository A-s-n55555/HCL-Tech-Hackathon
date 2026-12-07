"""Django admin for core models (PH-G2: users, cost centers). Owner: M1."""
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import AuditLog, CostCenter, DocumentSequence, Organization, User


@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    list_display = ("org_code", "legal_name", "gstin", "state", "payment_terms_days", "status")
    list_filter = ("status", "company_type", "state")
    search_fields = ("org_code", "legal_name", "gstin")


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    ordering = ("email",)
    list_display = ("email", "name", "designation", "organization", "role", "approver_type", "is_active")
    list_filter = ("organization", "role", "approver_type", "is_active")
    search_fields = ("email", "name")
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Profile", {"fields": ("name", "designation", "mobile", "organization", "cost_center", "role", "approver_type")}),
        ("Permissions", {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")}),
        ("Dates", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (None, {"classes": ("wide",), "fields": ("email", "name", "organization", "role", "password1", "password2")}),
    )


@admin.register(CostCenter)
class CostCenterAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "organization", "annual_budget", "spent", "head")
    list_filter = ("organization",)


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    """Read-only: the audit trail is append-only."""

    list_display = ("created_at", "organization", "actor", "event", "object_type", "object_id")
    list_filter = ("event", "organization")
    search_fields = ("object_id", "event")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(DocumentSequence)
class DocumentSequenceAdmin(admin.ModelAdmin):
    list_display = ("key", "last_value")
