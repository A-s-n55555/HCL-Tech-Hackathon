"""PO-MI-26-00794 with GRN-26-0211 and GRN-26-0219 (Appendix A history). Owner: M3."""
import datetime as dt
from decimal import Decimal

from django.utils import timezone

from apps.catalog.models import Supplier

from .models import GoodsReceipt, GoodsReceiptLine, PurchaseOrder, PurchaseOrderLine


def seed(ctx):
    req = ctx.req["REQ-2026-0431"]
    po = PurchaseOrder.objects.create(
        po_no="PO-MI-26-00794", organization=req.organization, requisition=req, supplier=Supplier.objects.get(code="SUP-APEX"),
        status=PurchaseOrder.Status.PARTLY_RECEIVED, subtotal=Decimal("1506000"), gst=Decimal("271080"),
        total=Decimal("1777080"), issued_at=timezone.make_aware(dt.datetime(2026, 11, 14, 11, 5)))
    lines = {}
    for rl in req.lines.all():
        chair = rl.item.sku == "EL-T2"
        lines[rl.item.sku] = PurchaseOrderLine.objects.create(
            po=po, item=rl.item, quantity=rl.quantity, unit_price=rl.unit_price, line_total=rl.line_total,
            promised_date=dt.date(2026, 11, 28) if chair else dt.date(2026, 11, 17),
            revised_date=dt.date(2026, 12, 5) if chair else None)
    g1 = GoodsReceipt.objects.create(grn_no="GRN-26-0211", po=po, received_by=ctx.user["meera"],
                                     received_on=dt.date(2026, 11, 16))
    for sku in ("VL-14", "CV-24", "DK-C1"):
        GoodsReceiptLine.objects.create(grn=g1, po_line=lines[sku], qty_received=20)
    g2 = GoodsReceipt.objects.create(grn_no="GRN-26-0219", po=po, received_by=ctx.user["meera"],
                                     received_on=dt.date(2026, 11, 22))
    GoodsReceiptLine.objects.create(grn=g2, po_line=lines["EL-T2"], qty_received=12)
    ctx.po["PO-MI-26-00794"] = po
    ctx.po_line.update(lines)
    ctx.log("orders: PO-MI-26-00794, GRN-26-0211, GRN-26-0219")
