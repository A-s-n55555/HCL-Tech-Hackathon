from django.contrib import admin

from .models import GoodsReceipt, GoodsReceiptLine, PurchaseOrder, PurchaseOrderLine


class POLineInline(admin.TabularInline):
    model = PurchaseOrderLine
    extra = 0


class GRNLineInline(admin.TabularInline):
    model = GoodsReceiptLine
    extra = 0


@admin.register(PurchaseOrder)
class PurchaseOrderAdmin(admin.ModelAdmin):
    list_display = ("po_no", "organization", "status", "total", "issued_at")
    list_filter = ("status", "organization")
    inlines = [POLineInline]


@admin.register(GoodsReceipt)
class GoodsReceiptAdmin(admin.ModelAdmin):
    list_display = ("grn_no", "po", "received_on", "received_by")
    inlines = [GRNLineInline]
