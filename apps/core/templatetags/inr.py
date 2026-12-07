"""{{ value|inr }} -> 15,06,000. STAND-IN (owner M1)."""
from django import template

from apps.core.money import format_inr

register = template.Library()


@register.filter(name="inr")
def inr(value):
    if value in (None, ""):
        return ""
    return format_inr(value)
