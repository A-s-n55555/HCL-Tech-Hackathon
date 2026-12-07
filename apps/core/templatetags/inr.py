"""{{ amount|inr }} -> 15,06,000 (Indian grouping). Registered as a template builtin. Owner: M1."""
from django import template

from apps.core.money import format_inr

register = template.Library()


@register.filter(name="inr")
def inr(value, paise=None):
    """{{ v|inr }} shows paise only when non-zero; {{ v|inr:True }} always shows them."""
    try:
        return format_inr(value, paise=paise)
    except (ValueError, TypeError):
        return value
