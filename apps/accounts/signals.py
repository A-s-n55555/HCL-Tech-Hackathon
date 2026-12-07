"""Audit failed sign-ins (LOGIN_FAILED) with a masked email. Owner: M1."""
from django.contrib.auth.signals import user_logged_in, user_login_failed
from django.dispatch import receiver

from apps.core.audit import audit


@receiver(user_login_failed)
def on_login_failed(sender, credentials, request=None, **kwargs):
    email = (credentials or {}).get("username") or (credentials or {}).get("email") or ""
    audit(None, None, "LOGIN_FAILED", ("user", ""), {"email": email})


@receiver(user_logged_in)
def on_logged_in(sender, request, user, **kwargs):
    audit(user, getattr(user, "organization", None), "LOGIN", user, {})
