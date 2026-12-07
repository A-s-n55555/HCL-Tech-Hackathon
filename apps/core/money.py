"""Money helpers (I-03). Owner: M1.

Money is Decimal everywhere, rounded ROUND_HALF_UP to 2 places; it becomes a JSON number only at
the API boundary (to_json_amount). The GST rate comes from settings.PROCUREHUB["GST_RATE"].
"""
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from django.conf import settings

TWO_PLACES = Decimal("0.01")


def money(x) -> Decimal:
    """Convert int/str/float/Decimal to a Decimal rounded half-up to 2 places."""
    if x is None:
        x = 0
    if isinstance(x, float):
        x = repr(x)  # avoid binary float artefacts: 0.1 -> '0.1'
    try:
        d = x if isinstance(x, Decimal) else Decimal(str(x).replace(",", "").strip())
    except InvalidOperation as exc:
        raise ValueError(f"Not a money amount: {x!r}") from exc
    return d.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def gst_rate() -> Decimal:
    return Decimal(str(settings.PROCUREHUB["GST_RATE"]))


def gst_for(subtotal) -> Decimal:
    """GST on a subtotal that excludes GST: 15,06,000 -> 2,71,080.00."""
    return money(money(subtotal) * gst_rate())


def to_json_amount(d):
    """Decimal -> int when whole (1506000), else float (87792.5). None stays None."""
    if d is None:
        return None
    d = money(d)
    return int(d) if d == d.to_integral_value() else float(d)


def format_inr(value, *, paise=None) -> str:
    """Indian digit grouping: 1506000 -> '15,06,000'; 87792.5 -> '87,792.50'.

    paise=None shows paise only when non-zero; True always; False never.
    """
    if value is None or value == "":
        return ""
    d = money(value)
    negative = d < 0
    d = abs(d)
    whole, frac = f"{d:.2f}".split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups + [tail])
    show_paise = paise if paise is not None else frac != "00"
    out = f"{whole}.{frac}" if show_paise else whole
    return f"-{out}" if negative else out
