from django.contrib import admin

from .models import ApprovalRule, ApprovalStep, Requisition, RequisitionLine


class LineInline(admin.TabularInline):
    model = RequisitionLine
    extra = 0


class StepInline(admin.TabularInline):
    model = ApprovalStep
    extra = 0


@admin.register(Requisition)
class RequisitionAdmin(admin.ModelAdmin):
    list_display = ("req_no", "organization", "requester", "cost_center", "status", "subtotal", "created_at")
    list_filter = ("status", "organization")
    inlines = [LineInline, StepInline]


@admin.register(ApprovalRule)
class ApprovalRuleAdmin(admin.ModelAdmin):
    list_display = ("version", "organization", "min_value", "max_value", "approver_sequence", "auto_approve",
                    "off_contract_addon", "is_active")
