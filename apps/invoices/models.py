"""Supplier invoices. Owner: M3."""
from django.conf import settings
from django.db import models

from apps.core.models import OrgScopedModel


class Invoice(OrgScopedModel):
    class Status(models.TextChoices):
        PENDING_MATCH = "PENDING_MATCH", "Pending match"
        MATCHED = "MATCHED", "Matched"
        MATCHED_PARTIAL = "MATCHED_PARTIAL", "Matched (partial)"
        ON_HOLD = "ON_HOLD", "On hold"
        RELEASED = "RELEASED", "Released"

    class Resolution(models.TextChoices):
        QUERY_SUPPLIER = "QUERY_SUPPLIER", "Query supplier"
        CREDIT_NOTE = "CREDIT_NOTE", "Credit note received"
        ACCEPT_VARIANCE = "ACCEPT_VARIANCE", "Accept variance"

    invoice_no = models.CharField(max_length=30)
    organization = models.ForeignKey("core.Organization", on_delete=models.PROTECT)
    supplier = models.ForeignKey("catalog.Supplier", on_delete=models.PROTECT)
    po = models.ForeignKey("orders.PurchaseOrder", on_delete=models.PROTECT, related_name="invoices")
    invoice_date = models.DateField()
    due_date = models.DateField()
    subtotal = models.DecimalField(max_digits=14, decimal_places=2)
    gst = models.DecimalField(max_digits=14, decimal_places=2)
    total = models.DecimalField(max_digits=14, decimal_places=2)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING_MATCH)
    variance_pct = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    hold_reason = models.TextField(blank=True)
    resolution = models.CharField(max_length=16, choices=Resolution.choices, blank=True)
    resolution_note = models.TextField(blank=True)
    released_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True)
    released_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["due_date", "invoice_no"]
        constraints = [models.UniqueConstraint(fields=["supplier", "invoice_no"], name="uq_invoice_supplier_no")]

    def __str__(self):
        return self.invoice_no


class InvoiceLine(models.Model):
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="lines")
    po_line = models.ForeignKey("orders.PurchaseOrderLine", on_delete=models.PROTECT, related_name="invoice_lines")
    quantity = models.PositiveIntegerField()
    unit_price = models.DecimalField(max_digits=12, decimal_places=2)
    line_total = models.DecimalField(max_digits=14, decimal_places=2)

    class Meta:
        ordering = ["id"]
