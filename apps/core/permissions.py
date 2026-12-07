"""
I-02 permissions. STAND-IN written by M2 against the frozen contract; owner M1.

@role_required(*roles); @api_login_required; api_error(code, message, status, fields=None) -> JsonResponse
"""
from functools import wraps

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import render


def api_error(code, message, status, fields=None):
    return JsonResponse({"error": {"code": code, "message": message, "fields": fields or {}}}, status=status)


def api_login_required(view):
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return api_error("NOT_AUTHENTICATED", "Sign in to continue.", 401)
        return view(request, *args, **kwargs)

    return wrapper


def role_required(*roles):
    """Pages: redirect to login when signed out, 403 page for a wrong role. JSON (/api/): JSON errors."""

    def decorator(view):
        @wraps(view)
        def checked(request, *args, **kwargs):
            if request.user.role not in roles or request.user.organization_id is None:
                if request.path.startswith("/api/"):
                    return api_error("FORBIDDEN", "You do not have access to this page.", 403)
                return render(request, "403.html", status=403)
            return view(request, *args, **kwargs)

        @wraps(view)
        def entry(request, *args, **kwargs):
            if request.path.startswith("/api/"):
                return api_login_required(checked)(request, *args, **kwargs)
            return login_required(checked)(request, *args, **kwargs)

        return entry

    return decorator
