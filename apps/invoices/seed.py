"""Invoices INV-26-7731 / 7742 / 7758 for PO-MI-26-00794 (Appendix A). Owner: M3."""
import datetime as dt
from decimal import Decimal

from apps.core.money import gst_for, money

from .matching import apply_match
from .models import Invoice, InvoiceLine

INVOICES = [
    ("INV-26-7731", dt.date(2026, 11, 23), [("VL-14", 20, 52700), ("CV-24", 20, 8900)]),
    ("INV-26-7742", dt.date(2026, 11, 24), [("DK-C1", 20, 7650)]),
    ("INV-26-7758", dt.date(2026, 11, 25), [("EL-T2", 12, 6200)]),
]


def seed(ctx):
    po = ctx.po["PO-MI-26-00794"]
    org = po.organization
    for no, date, lines in INVOICES:
        subtotal = money(sum(Decimal(p) * q for _, q, p in lines))
        inv = Invoice.objects.create(
            invoice_no=no, organization=org, supplier=po.supplier, po=po, invoice_date=date,
            due_date=date + dt.timedelta(days=org.payment_terms_days), subtotal=subtotal, gst=gst_for(subtotal),
            total=money(subtotal + gst_for(subtotal)))
        for sku, q, p in lines:
            InvoiceLine.objects.create(invoice=inv, po_line=ctx.po_line[sku], quantity=q, unit_price=Decimal(p),
                                       line_total=money(Decimal(p) * q))
        apply_match(inv)
    ctx.log("invoices: INV-26-7731, INV-26-7742, INV-26-7758")
