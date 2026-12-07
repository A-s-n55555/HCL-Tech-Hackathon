"""PO issue, goods receipt, received quantities (I-32 receiver, I-33). Owner: M3."""
import datetime as dt
from collections import defaultdict

from django.db import transaction
from django.db.models import Sum

from apps.core import clock
from apps.core.audit import audit
from apps.core.errors import DomainError
from apps.core.models import CostCenter
from apps.core.money import gst_for, money
from apps.core.numbering import next_number

from .models import GoodsReceipt, GoodsReceiptLine, PurchaseOrder, PurchaseOrderLine


def _po_key(org):
    prefix = org.org_code.split("-")[0][:2].upper()
    yy = clock.today().year % 100
    return f"PO-{prefix}-{yy}"


@transaction.atomic
def issue_po(requisition, actor=None) -> PurchaseOrder:
    """One PO per supplier; budget committed in the same transaction. Idempotent."""
    existing = requisition.purchase_orders.first()
    if existing:
        return existing
    by_supplier = defaultdict(list)
    for ln in requisition.lines.select_related("item", "item__supplier"):
        by_supplier[ln.item.supplier].append(ln)
    key = _po_key(requisition.organization)
    first = None
    for supplier, lines in by_supplier.items():
        subtotal = money(sum(ln.line_total for ln in lines))
        po = PurchaseOrder.objects.create(
            po_no=next_number(key, key + "-{n:05d}"), organization=requisition.organization,
            requisition=requisition, supplier=supplier, subtotal=subtotal, gst=gst_for(subtotal),
            total=money(subtotal + gst_for(subtotal)), issued_at=clock.now())
        for ln in lines:
            promised = ln.later_date if ln.qty_later else clock.today() + dt.timedelta(days=ln.item.lead_time_days)
            PurchaseOrderLine.objects.create(po=po, item=ln.item, quantity=ln.quantity, unit_price=ln.unit_price,
                                             line_total=ln.line_total, promised_date=promised)
        audit(actor, requisition.organization, "PO_ISSUED", po,
              {"requisition": requisition.req_no, "total": str(po.total)})
        first = first or po
    cc = CostCenter.objects.select_for_update().get(pk=requisition.cost_center_id)
    cc.spent = money(cc.spent + requisition.subtotal)
    cc.save(update_fields=["spent"])
    audit(actor, requisition.organization, "BUDGET_COMMITTED", requisition,
          {"cost_center": cc.code, "amount": str(requisition.subtotal), "spent": str(cc.spent)})
    requisition.status = "ORDERED"
    requisition.save(update_fields=["status"])
    return first


def received_qty(po_line) -> int:
    """Accepted quantity = received - damaged, over all goods receipts (I-33)."""
    agg = po_line.receipt_lines.aggregate(r=Sum("qty_received"), d=Sum("qty_damaged"))
    return (agg["r"] or 0) - (agg["d"] or 0)


def po_lines_for_match(po):
    return po.lines.select_related("item").annotate(
        accepted=Sum("receipt_lines__qty_received") - Sum("receipt_lines__qty_damaged"))


def line_progress(po):
    """Per line: ordered, accepted, damaged, open (backorder) and the expected date."""
    rows = []
    for ln in po.lines.select_related("item"):
        agg = ln.receipt_lines.aggregate(r=Sum("qty_received"), d=Sum("qty_damaged"))
        rec, dmg = agg["r"] or 0, agg["d"] or 0
        rows.append({"line": ln, "received": rec, "damaged": dmg, "accepted": rec - dmg,
                     "open": max(ln.quantity - (rec - dmg), 0), "expected": ln.revised_date or ln.promised_date})
    return rows


@transaction.atomic
def record_receipt(po, user, quantities: dict, received_on=None) -> GoodsReceipt:
    """PH-E3/E4: quantities = {po_line_id: (received, damaged)}. Received never exceeds what is open."""
    po = PurchaseOrder.objects.select_for_update().get(pk=po.pk)
    if po.status in (PurchaseOrder.Status.RECEIVED, PurchaseOrder.Status.CLOSED, PurchaseOrder.Status.CANCELLED):
        raise DomainError("INVALID_STATE", f"{po.po_no} is {po.get_status_display().lower()}.", status=409)
    lines = {ln.pk: ln for ln in PurchaseOrderLine.objects.select_for_update().filter(po=po).select_related("item")}
    clean, errors = [], {}
    for line_id, (rec, dmg) in quantities.items():
        ln = lines.get(int(line_id))
        if ln is None:
            continue
        rec, dmg = int(rec or 0), int(dmg or 0)
        if rec < 0 or dmg < 0:
            errors[str(ln.pk)] = "Quantities cannot be negative."
            continue
        if dmg > rec:
            errors[str(ln.pk)] = "Damaged cannot exceed received."
            continue
        open_qty = ln.quantity - received_qty(ln)
        if rec - dmg > open_qty:
            errors[str(ln.pk)] = f"Only {open_qty} x {ln.item.name} remain to be received."
            continue
        if rec:
            clean.append((ln, rec, dmg))
    if errors:
        raise DomainError("OVER_RECEIPT", " ".join(errors.values()), fields=errors)
    if not clean:
        raise DomainError("VALIDATION_ERROR", "Enter the quantity received for at least one line.")
    yy = clock.today().year % 100
    grn = GoodsReceipt.objects.create(grn_no=next_number(f"GRN-{yy}", f"GRN-{yy}-{{n:04d}}"), po=po,
                                      received_by=user, received_on=received_on or clock.today())
    for ln, rec, dmg in clean:
        GoodsReceiptLine.objects.create(grn=grn, po_line=ln, qty_received=rec, qty_damaged=dmg)
    fully = all(received_qty(ln) >= ln.quantity for ln in lines.values())
    po.status = PurchaseOrder.Status.RECEIVED if fully else PurchaseOrder.Status.PARTLY_RECEIVED
    po.save(update_fields=["status"])
    audit(user, po.organization, "GRN_RECORDED", grn,
          {"po": po.po_no, "lines": {ln.item.sku: [rec, dmg] for ln, rec, dmg in clean}, "po_status": po.status})
    return grn
