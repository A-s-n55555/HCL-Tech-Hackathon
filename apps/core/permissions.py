"""View decorators and the JSON error shape (I-02). Owner: M1.

Usage
    @login_required
    @role_required("BUYER")
    def item_list(request): ...

    @api_login_required
    @role_required("BUYER")
    def cart_api(request): ...

role_required answers JSON for /api/ paths and renders 403.html for pages.
"""
from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.http import JsonResponse


def api_error(code, message, status, fields=None):
    """{"error": {"code": ..., "message": ..., "fields": {...}}} with the given HTTP status."""
    return JsonResponse(
        {"error": {"code": code, "message": message, "fields": fields or {}}}, status=status
    )


def _is_api(request):
    return request.path.startswith("/api/")


def api_login_required(view):
    """401 JSON instead of a redirect to /login/ for anonymous callers of JSON endpoints."""

    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return api_error("NOT_AUTHENTICATED", "Sign in to continue.", 401)
        return view(request, *args, **kwargs)

    return wrapper


def role_required(*roles):
    """Allow only users whose role is in `roles`. Anonymous users go to login (or get 401 JSON)."""

    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            user = request.user
            if not user.is_authenticated:
                if _is_api(request):
                    return api_error("NOT_AUTHENTICATED", "Sign in to continue.", 401)
                return redirect_to_login(request.get_full_path())
            if roles and getattr(user, "role", None) not in roles:
                if _is_api(request):
                    return api_error("FORBIDDEN", "You do not have access to this page.", 403)
                raise PermissionDenied("You do not have access to this page.")
            return view(request, *args, **kwargs)

        wrapper.allowed_roles = roles
        return wrapper

    return decorator


def active_company_required(view):
    """PH-A5: users of a company still Pending verification cannot see prices or submit requisitions."""

    @wraps(view)
    def wrapper(request, *args, **kwargs):
        org = getattr(request.user, "organization", None)
        if org is None or org.status != "ACTIVE":
            message = "Your company is pending GSTIN verification. Contract prices and requisitions unlock once it is verified."
            if _is_api(request):
                return api_error("COMPANY_PENDING", message, 403)
            raise PermissionDenied(message)
        return view(request, *args, **kwargs)

    return wrapper
