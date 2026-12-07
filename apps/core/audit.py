"""Audit trail writer (I-04). Owner: M1.

audit(actor, org, event, obj, data=None) -> AuditLog

`obj` may be a model instance, a (type, id) tuple, a string id or None. String values in `data`
are PII-masked (GSTIN, PAN, email, mobile) before they are stored.
"""
import re

from .models import AuditLog

_NUMBER_ATTRS = ("number", "req_no", "po_no", "grn_no", "invoice_no", "org_code", "sku", "doc_key")

# Minimal masking used only until ai_core.masking (M2) is available.
_FALLBACK_PATTERNS = [
    (re.compile(r"\b[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b"), lambda m: m.group(0)[:2] + "*" * 11 + m.group(0)[-2:]),
    (re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b"), lambda m: m.group(0)[:2] + "*" * 7 + m.group(0)[-1]),
    (re.compile(r"\b([A-Za-z0-9._%+-])[A-Za-z0-9._%+-]*@([A-Za-z0-9.-]+\.[A-Za-z]{2,})\b"), lambda m: f"{m.group(1)}***@{m.group(2)}"),
    (re.compile(r"(?<!\d)(\+91[- ]?)?[6-9]\d{9}(?!\d)"), lambda m: "******" + m.group(0)[-4:]),
]


def _fallback_mask(text: str) -> str:
    for pattern, repl in _FALLBACK_PATTERNS:
        text = pattern.sub(repl, text)
    return text


def mask_text(text: str) -> str:
    try:
        from apps.ai_core.masking import mask_pii
    except ImportError:
        return _fallback_mask(text)
    return mask_pii(text)


def _mask_data(value):
    if isinstance(value, str):
        return mask_text(value)
    if isinstance(value, dict):
        return {k: _mask_data(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_mask_data(v) for v in value]
    return value


def _describe(obj):
    if obj is None:
        return "", ""
    if isinstance(obj, tuple) and len(obj) == 2:
        return str(obj[0])[:40], str(obj[1])[:40]
    if isinstance(obj, str):
        return "", obj[:40]
    meta = getattr(obj, "_meta", None)
    object_type = meta.model_name if meta else type(obj).__name__.lower()
    for attr in _NUMBER_ATTRS:
        value = getattr(obj, attr, None)
        if value:
            return object_type[:40], str(value)[:40]
    return object_type[:40], str(getattr(obj, "pk", ""))[:40]


def audit(actor, org, event, obj, data=None) -> AuditLog:
    object_type, object_id = _describe(obj)
    if actor is not None and not getattr(actor, "pk", None):
        actor = None  # AnonymousUser
    return AuditLog.objects.create(
        organization=org,
        actor=actor,
        event=event[:40],
        object_type=object_type,
        object_id=object_id,
        data=_mask_data(data or {}),
    )
