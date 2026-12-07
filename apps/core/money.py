"""
I-03 money. STAND-IN written by M2 against the frozen contract; owner M1.

money(x) -> Decimal; gst_for(subtotal) -> Decimal; to_json_amount(d) -> int|float. ROUND_HALF_UP, 2 dp.
"""
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings

TWO_PLACES = Decimal("0.01")


def money(x):
    return Decimal(str(x)).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def gst_for(subtotal):
    return money(Decimal(str(subtotal)) * Decimal(str(settings.PROCUREHUB["GST_RATE"])))


def to_json_amount(d):
    if d is None:
        return None
    d = money(d)
    return int(d) if d == d.to_integral_value() else float(d)


def format_inr(value):
    """Indian digit grouping: 1506000 -> '15,06,000'; 1234.5 -> '1,234.50'."""
    d = money(value)
    sign = "-" if d < 0 else ""
    whole, frac = f"{abs(d):.2f}".split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups + [tail])
    return f"{sign}{whole}" if frac == "00" else f"{sign}{whole}.{frac}"
