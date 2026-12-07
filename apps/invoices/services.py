"""Release, resolve, record and summarise invoices. Owner: M3."""
import datetime as dt
from decimal import Decimal

from django.db import transaction

from apps.core import clock
from apps.core.audit import audit
from apps.core.errors import DomainError
from apps.core.money import gst_for, money

from .matching import apply_match
from .models import Invoice, InvoiceLine

RELEASABLE = (Invoice.Status.MATCHED, Invoice.Status.MATCHED_PARTIAL)


@transaction.atomic
def release_invoice(invoice: Invoice, user) -> Invoice:
    """PH-F3: the match is re-run on the server before every release; the browser is never trusted."""
    invoice = Invoice.objects.select_for_update().get(pk=invoice.pk)
    if invoice.status == Invoice.Status.RELEASED:
        raise DomainError("INVALID_STATE", "This invoice is already released.", status=409)
    result = apply_match(invoice)
    if result.status not in RELEASABLE:
        raise DomainError("INVALID_STATE", f"On hold: {result.reason}. Resolve it first.", status=409)
    invoice.status = Invoice.Status.RELEASED
    invoice.released_by = user
    invoice.released_at = clock.now()
    invoice.save()
    audit(user, invoice.organization, "INVOICE_RELEASED", invoice, {"total": str(invoice.total)})
    return invoice


@transaction.atomic
def resolve_invoice(invoice: Invoice, user, resolution: str, note: str) -> Invoice:
    """PH-F5: query supplier (stays on hold), credit note (bill at PO price), accept variance."""
    invoice = Invoice.objects.select_for_update().get(pk=invoice.pk)
    if invoice.status != Invoice.Status.ON_HOLD:
        raise DomainError("INVALID_STATE", "Only an invoice on hold can be resolved.", status=409)
    if resolution not in Invoice.Resolution.values:
        raise DomainError("VALIDATION_ERROR", "Choose a resolution.")
    if not (note or "").strip():
        raise DomainError("REASON_REQUIRED", "Add a note explaining the resolution.")
    invoice.resolution, invoice.resolution_note = resolution, note.strip()
    if resolution == Invoice.Resolution.CREDIT_NOTE:  # PH-F6: credit note reduces the payable amount
        before = invoice.total
        for il in invoice.lines.select_related("po_line"):
            if il.unit_price > il.po_line.unit_price:
                il.unit_price = il.po_line.unit_price
                il.line_total = money(il.unit_price * il.quantity)
                il.save()
        _retotal(invoice)
        audit(user, invoice.organization, "CREDIT_NOTE", invoice, {"before": str(before), "after": str(invoice.total)})
    invoice.save()
    audit(user, invoice.organization, "INVOICE_RESOLVED", invoice, {"resolution": resolution, "note": note})
    if resolution != Invoice.Resolution.QUERY_SUPPLIER:
        apply_match(invoice)
    return invoice


def _retotal(invoice):
    invoice.subtotal = money(sum(il.line_total for il in invoice.lines.all()))
    invoice.gst = gst_for(invoice.subtotal)
    invoice.total = money(invoice.subtotal + invoice.gst)


@transaction.atomic
def record_invoice(user, po, invoice_no: str, invoice_date, lines: list) -> Invoice:
    """Enter a supplier invoice against a PO. lines = [(po_line, qty, unit_price)]."""
    lines = [(pl, int(q), money(p)) for pl, q, p in lines if int(q or 0) > 0]
    if not lines:
        raise DomainError("VALIDATION_ERROR", "Enter at least one invoiced line.")
    if Invoice.objects.filter(supplier=po.supplier, invoice_no=invoice_no).exists():
        raise DomainError("VALIDATION_ERROR", "This supplier invoice number already exists.")
    org = po.organization
    inv = Invoice.objects.create(
        invoice_no=invoice_no, organization=org, supplier=po.supplier, po=po, invoice_date=invoice_date,
        due_date=invoice_date + dt.timedelta(days=org.payment_terms_days), subtotal=Decimal(0), gst=Decimal(0),
        total=Decimal(0))
    for pl, q, p in lines:
        InvoiceLine.objects.create(invoice=inv, po_line=pl, quantity=q, unit_price=p, line_total=money(p * q))
    _retotal(inv)
    inv.save()
    apply_match(inv)
    audit(user, org, "INVOICE_RECORDED", inv, {"po": po.po_no, "status": inv.status})
    if inv.status == Invoice.Status.ON_HOLD:
        audit(None, org, "INVOICE_HELD", inv, {"reason": inv.hold_reason})
    return inv


def summary_tiles(org) -> dict:
    """PH-F4: open, ready to pay, on hold, next due date."""
    open_qs = Invoice.objects.for_org(org).exclude(status=Invoice.Status.RELEASED)
    ready = [i for i in open_qs if i.status in RELEASABLE]
    hold = [i for i in open_qs if i.status == Invoice.Status.ON_HOLD]
    nxt = open_qs.order_by("due_date").first()
    return {"open": money(sum((i.total for i in open_qs), Decimal(0))),
            "ready": money(sum((i.total for i in ready), Decimal(0))),
            "hold": money(sum((i.total for i in hold), Decimal(0))),
            "next_due": nxt.due_date if nxt else None, "count_open": open_qs.count()}
