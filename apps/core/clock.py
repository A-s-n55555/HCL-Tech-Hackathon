"""Demo-aware clock (I-05). Owner: M1.

All date logic calls clock.today() / clock.now() instead of date.today() / timezone.now(), so the
demo data (25 Nov 2026) behaves the same on every run. PROCUREHUB_DEMO_DATE empty = real date.
"""
import datetime as dt

from django.conf import settings
from django.utils import timezone


def _demo_date():
    value = settings.PROCUREHUB.get("DEMO_DATE") or ""
    if isinstance(value, dt.date):
        return value
    value = str(value).strip()
    return dt.date.fromisoformat(value) if value else None


def today() -> dt.date:
    demo = _demo_date()
    return demo if demo else timezone.localdate()


def now() -> dt.datetime:
    """Aware datetime: the demo date combined with the current local time of day."""
    real = timezone.localtime()
    demo = _demo_date()
    if not demo:
        return real
    return real.replace(year=demo.year, month=demo.month, day=demo.day)
