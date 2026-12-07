"""Requisitions and approvals. Owner: M3."""
from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.core.models import OrgScopedModel


class ApprovalRule(models.Model):
    """The approval matrix stored as data, not code (PH-D2). organization = null -> platform default."""

    organization = models.ForeignKey("core.Organization", on_delete=models.CASCADE, null=True, blank=True)
    version = models.CharField(max_length=10)
    min_value = models.DecimalField(max_digits=14, decimal_places=2)
    max_value = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    approver_sequence = models.JSONField(default=list, blank=True)
    auto_approve = models.BooleanField(default=False)
    off_contract_addon = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["off_contract_addon", "min_value"]

    def __str__(self):
        top = self.max_value if self.max_value is not None else "above"
        return f"{self.version}: {self.min_value}-{top} -> {self.approver_sequence or 'auto'}"


class Requisition(OrgScopedModel):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        SUBMITTED = "SUBMITTED", "Submitted"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"
        SENT_BACK = "SENT_BACK", "Sent back"
        ORDERED = "ORDERED", "Ordered"

    class Source(models.TextChoices):
        CART = "CART", "Cart"
        AI_A = "AI_A", "Buying assistant"

    req_no = models.CharField(max_length=20, unique=True)
    organization = models.ForeignKey("core.Organization", on_delete=models.PROTECT)
    requester = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="requisitions")
    cost_center = models.ForeignKey("core.CostCenter", on_delete=models.PROTECT)
    delivery_location = models.CharField(max_length=120)
    required_by = models.DateField()
    justification = models.TextField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    subtotal = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    gst = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    rule_version = models.CharField(max_length=10, blank=True)
    source = models.CharField(max_length=10, choices=Source.choices, default=Source.CART)
    created_at = models.DateTimeField(auto_now_add=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["organization", "status"], name="req_org_status")]
        constraints = [models.CheckConstraint(condition=Q(subtotal__gte=0), name="req_subtotal_gte_0")]

    @property
    def has_off_contract(self):
        return self.lines.filter(on_contract=False).exists()

    def __str__(self):
        return self.req_no


class RequisitionLine(models.Model):
    requisition = models.ForeignKey(Requisition, on_delete=models.CASCADE, related_name="lines")
    item = models.ForeignKey("catalog.CatalogItem", on_delete=models.PROTECT)
    quantity = models.PositiveIntegerField()
    unit_price = models.DecimalField(max_digits=12, decimal_places=2)
    line_total = models.DecimalField(max_digits=14, decimal_places=2)
    list_unit_price = models.DecimalField(max_digits=12, decimal_places=2)
    on_contract = models.BooleanField(default=True)
    qty_now = models.PositiveIntegerField(default=0)
    qty_later = models.PositiveIntegerField(default=0)
    later_date = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(fields=["requisition", "item"], name="uq_reqline_item"),
            models.CheckConstraint(condition=Q(quantity__gte=1), name="reqline_qty_gte_1"),
        ]


class ApprovalStep(models.Model):
    class Decision(models.TextChoices):
        WAITING = "WAITING", "Waiting"
        PENDING = "PENDING", "Pending"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"
        SENT_BACK = "SENT_BACK", "Sent back"

    requisition = models.ForeignKey(Requisition, on_delete=models.CASCADE, related_name="steps")
    step_no = models.PositiveSmallIntegerField()
    approver_type = models.CharField(max_length=16)
    approver = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="approval_steps")
    decision = models.CharField(max_length=10, choices=Decision.choices, default=Decision.WAITING)
    comment = models.TextField(blank=True)
    activated_at = models.DateTimeField(null=True, blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["requisition", "step_no"]
        constraints = [
            models.UniqueConstraint(fields=["requisition", "step_no"], name="uq_step_no"),
            models.CheckConstraint(condition=~Q(decision__in=["REJECTED", "SENT_BACK"]) | ~Q(comment=""),
                                   name="step_reason_required"),
        ]

    @property
    def waiting_hours(self):
        from apps.core import clock
        if not self.activated_at:
            return 0
        end = self.decided_at or clock.now()
        return max(0, (end - self.activated_at).total_seconds() / 3600)

    @property
    def sla(self):
        """PH-D5: reminder due at 24 h, overdue at 48 h."""
        if self.decision != self.Decision.PENDING:
            return ""
        h = self.waiting_hours
        return "OVERDUE" if h >= 48 else "REMINDER" if h >= 24 else ""
