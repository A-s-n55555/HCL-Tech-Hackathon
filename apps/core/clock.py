"""
I-05 clock. STAND-IN written by M2 against the frozen contract; owner M1.

today() -> date; now() -> datetime. Honours PROCUREHUB_DEMO_DATE (2026-11-25).
"""
import datetime as dt

from django.conf import settings
from django.utils import timezone


def today():
    demo = settings.PROCUREHUB.get("DEMO_DATE")
    if demo:
        return dt.date.fromisoformat(demo)
    return timezone.localdate()


def now():
    demo = settings.PROCUREHUB.get("DEMO_DATE")
    current = timezone.now()
    if demo:
        d = dt.date.fromisoformat(demo)
        return current.replace(year=d.year, month=d.month, day=d.day)
    return current
