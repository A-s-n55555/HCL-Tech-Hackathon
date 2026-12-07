"""Three-way match: PO x goods receipt x invoice (PH-F2). Owner: M3. Rules in code, 1% price tolerance."""
from dataclasses import dataclass, field
from decimal import Decimal

from django.conf import settings
from django.db.models import Sum

from apps.core.money import format_inr
from apps.orders.services import received_qty

from .models import Invoice


@dataclass
class LineResult:
    sku: str
    name: str
    po_price: Decimal
    inv_price: Decimal
    variance_pct: Decimal
    ordered: int
    received: int
    invoiced: int
    previously_invoiced: int
    price_ok: bool
    qty_ok: bool


@dataclass
class MatchResult:
    status: str
    variance_pct: Decimal | None
    reason: str
    lines: list = field(default_factory=list)


def _pct(inv, po):
    return ((inv - po) / po * 100).quantize(Decimal("0.01"))


def three_way_match(invoice: Invoice) -> MatchResult:
    tol = Decimal(str(settings.PROCUREHUB["PRICE_TOLERANCE_PCT"]))
    accept_variance = invoice.resolution == Invoice.Resolution.ACCEPT_VARIANCE
    results, reasons, partial, worst = [], [], False, None
    for il in invoice.lines.select_related("po_line", "po_line__item"):
        pl = il.po_line
        variance = _pct(il.unit_price, pl.unit_price)
        received = received_qty(pl)
        prev = (pl.invoice_lines.exclude(invoice=invoice).exclude(invoice__status=Invoice.Status.ON_HOLD)
                .aggregate(q=Sum("quantity"))["q"] or 0)
        price_ok = abs(variance) <= tol or accept_variance
        qty_ok = prev + il.quantity <= received
        if not price_ok:
            reasons.append(f"{pl.item.sku} unit price {format_inr(il.unit_price)} vs PO "
                           f"{format_inr(pl.unit_price)} ({variance:+.1f}%) > {tol:.0f}%")
        if not qty_ok:
            reasons.append(f"{pl.item.sku} invoiced {prev + il.quantity} but only {received} received")
        if prev + il.quantity < pl.quantity:
            partial = True
        if worst is None or abs(variance) > abs(worst):
            worst = variance
        results.append(LineResult(pl.item.sku, pl.item.name, pl.unit_price, il.unit_price, variance, pl.quantity,
                                  received, il.quantity, prev, price_ok, qty_ok))
    if not results:
        return MatchResult(Invoice.Status.ON_HOLD, None, "Invoice has no lines.", [])
    if reasons:
        return MatchResult(Invoice.Status.ON_HOLD, worst, "; ".join(reasons), results)
    status = Invoice.Status.MATCHED_PARTIAL if partial else Invoice.Status.MATCHED
    return MatchResult(status, worst, "", results)


def apply_match(invoice: Invoice) -> MatchResult:
    """Run the match and store the outcome (never on a released invoice)."""
    result = three_way_match(invoice)
    if invoice.status != Invoice.Status.RELEASED:
        invoice.status = result.status
        invoice.variance_pct = result.variance_pct
        invoice.hold_reason = result.reason
        invoice.save(update_fields=["status", "variance_pct", "hold_reason"])
    return result
