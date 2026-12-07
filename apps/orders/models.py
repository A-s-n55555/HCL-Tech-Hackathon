"""Purchase orders and goods receipts. Owner: M3."""
from django.conf import settings
from django.db import models
from django.db.models import F, Q

from apps.core.models import OrgScopedModel


class PurchaseOrder(OrgScopedModel):
    class Status(models.TextChoices):
        ISSUED = "ISSUED", "Issued"
        PARTLY_RECEIVED = "PARTLY_RECEIVED", "Partly received"
        RECEIVED = "RECEIVED", "Received"
        CLOSED = "CLOSED", "Closed"
        CANCELLED = "CANCELLED", "Cancelled"

    po_no = models.CharField(max_length=20, unique=True)
    organization = models.ForeignKey("core.Organization", on_delete=models.PROTECT)
    requisition = models.ForeignKey("procurement.Requisition", on_delete=models.PROTECT,
                                    related_name="purchase_orders")
    supplier = models.ForeignKey("catalog.Supplier", on_delete=models.PROTECT)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.ISSUED)
    subtotal = models.DecimalField(max_digits=14, decimal_places=2)
    gst = models.DecimalField(max_digits=14, decimal_places=2)
    total = models.DecimalField(max_digits=14, decimal_places=2)
    issued_at = models.DateTimeField()

    class Meta:
        ordering = ["-issued_at"]
        indexes = [models.Index(fields=["organization", "status"], name="po_org_status")]
        constraints = [models.UniqueConstraint(fields=["requisition", "supplier"], name="uq_po_req_supplier")]

    def __str__(self):
        return self.po_no


class PurchaseOrderLine(models.Model):
    po = models.ForeignKey(PurchaseOrder, on_delete=models.CASCADE, related_name="lines")
    item = models.ForeignKey("catalog.CatalogItem", on_delete=models.PROTECT)
    quantity = models.PositiveIntegerField()
    unit_price = models.DecimalField(max_digits=12, decimal_places=2)
    line_total = models.DecimalField(max_digits=14, decimal_places=2)
    promised_date = models.DateField()
    revised_date = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(fields=["po", "item"], name="uq_poline_item"),
            models.CheckConstraint(condition=Q(quantity__gte=1), name="poline_qty_gte_1"),
        ]

    def __str__(self):
        return f"{self.po.po_no} {self.item.sku} x{self.quantity}"


class GoodsReceipt(models.Model):
    grn_no = models.CharField(max_length=20, unique=True)
    po = models.ForeignKey(PurchaseOrder, on_delete=models.PROTECT, related_name="receipts")
    received_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    received_on = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["received_on", "id"]

    def __str__(self):
        return self.grn_no


class GoodsReceiptLine(models.Model):
    grn = models.ForeignKey(GoodsReceipt, on_delete=models.CASCADE, related_name="lines")
    po_line = models.ForeignKey(PurchaseOrderLine, on_delete=models.PROTECT, related_name="receipt_lines")
    qty_received = models.PositiveIntegerField()
    qty_damaged = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(qty_damaged__lte=F("qty_received")),
                                              name="grn_damaged_lte_received")]
