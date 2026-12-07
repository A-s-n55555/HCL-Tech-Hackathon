"""Template filters for M3's pages (requisitions, orders, invoices). Owner: M3.

    {% load m3_tags %}
    {{ req.status|status_badge }}   -> Bootstrap colour for a status badge ('success', 'danger', ...)
    {{ step.approver_type|label }}  -> 'Department head' for 'DEPT_HEAD'
    {{ errors|get_item:key }}       -> errors[key] (dict lookup with a variable key)
"""
from django import template

from apps.core.models import User

register = template.Library()

_BADGES = {
    # requisitions and approval steps
    "DRAFT": "secondary", "SUBMITTED": "primary", "PENDING": "warning", "WAITING": "light",
    "APPROVED": "success", "REJECTED": "danger", "SENT_BACK": "warning", "ORDERED": "success",
    # purchase orders
    "ISSUED": "primary", "PARTLY_RECEIVED": "warning", "RECEIVED": "success", "CLOSED": "secondary",
    "CANCELLED": "dark",
    # invoices
    "PENDING_MATCH": "secondary", "MATCHED": "success", "MATCHED_PARTIAL": "info", "ON_HOLD": "danger",
    "RELEASED": "dark",
}

_LABELS = dict(User.ApproverType.choices)


@register.filter
def status_badge(status):
    return _BADGES.get(str(status), "secondary")


@register.filter
def label(code):
    return _LABELS.get(str(code), str(code))


@register.filter
def get_item(mapping, key):
    if not mapping:
        return None
    return mapping.get(key, mapping.get(str(key)))
