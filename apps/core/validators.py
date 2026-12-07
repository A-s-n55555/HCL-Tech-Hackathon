"""Field and password validators (GSTIN, PAN, PIN code, strong password). Owner: M1."""
import re

from django.core.exceptions import ValidationError

GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
PAN_RE = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")
PIN_RE = re.compile(r"^[1-9][0-9]{5}$")
MOBILE_RE = re.compile(r"^(\+91[- ]?)?[6-9][0-9]{9}$")


def validate_gstin(value):
    value = (value or "").strip().upper()
    if len(value) != 15:
        raise ValidationError("GSTIN must be exactly 15 characters.", code="gstin_length")
    if not GSTIN_RE.match(value):
        raise ValidationError(
            "Enter a valid GSTIN, for example 36ABCDE1234F1Z5.", code="gstin_format"
        )
    state_code = int(value[:2])
    if not 1 <= state_code <= 38 and state_code != 97:
        raise ValidationError("The first two digits of the GSTIN must be a valid state code.", code="gstin_state")


def validate_pan(value):
    value = (value or "").strip().upper()
    if not PAN_RE.match(value):
        raise ValidationError("Enter a valid 10-character PAN, for example ABCDE1234F.", code="pan_format")


def validate_pan_matches_gstin(pan, gstin):
    if pan and gstin and gstin[2:12] != pan:
        raise ValidationError("PAN must match characters 3 to 12 of the GSTIN.", code="pan_mismatch")


def validate_pin_code(value):
    if value and not PIN_RE.match(value):
        raise ValidationError("Enter a valid 6-digit PIN code.", code="pin_format")


def validate_mobile(value):
    if value and not MOBILE_RE.match(value.replace(" ", "")):
        raise ValidationError("Enter a valid 10-digit Indian mobile number.", code="mobile_format")


class StrongPasswordValidator:
    """At least one upper-case letter, one lower-case letter, one digit and one symbol."""

    message = "Use at least 8 characters with an upper-case letter, a lower-case letter, a digit and a symbol."

    def validate(self, password, user=None):
        checks = [
            re.search(r"[A-Z]", password),
            re.search(r"[a-z]", password),
            re.search(r"[0-9]", password),
            re.search(r"[^A-Za-z0-9]", password),
        ]
        if len(password) < 8 or not all(checks):
            raise ValidationError(self.message, code="password_weak")

    def get_help_text(self):
        return self.message
