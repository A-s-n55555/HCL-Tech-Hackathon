"""
PII masking (owner M2): mask_pii() runs on every user message before it reaches a model or the AI log,
and MaskPIIFilter applies the same rules to every log line (configured in settings.LOGGING).
"""
import logging
import re

# Order matters: a GSTIN contains a PAN, so GSTINs are replaced first.
_RULES = [
    ("[GSTIN]", re.compile(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][0-9A-Z]Z[0-9A-Z]\b")),
    ("[PAN]", re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")),
    ("[EMAIL]", re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")),
    ("[MOBILE]", re.compile(r"(?<![\d,.])(?:\+91[\s-]?|0)?[6-9]\d{4}[\s-]?\d{5}(?![\d,])")),
]


def mask_pii(text):
    if not text:
        return text
    for token, pattern in _RULES:
        text = pattern.sub(token, text)
    return text


class MaskPIIFilter(logging.Filter):
    def filter(self, record):
        try:
            message = record.getMessage()
        except Exception:  # a broken format string must not stop logging
            return True
        record.msg = mask_pii(message)
        record.args = None
        return True
