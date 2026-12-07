"""Core views: /healthz/ and the error handlers. Owner: M1."""
import logging

import requests
from django.conf import settings
from django.core.cache import cache
from django.db import connection
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET

log = logging.getLogger(__name__)
AI_CACHE_KEY = "healthz:ai"
AI_CACHE_SECONDS = 30


def _ai_status():
    """AI reachability, cached for 30 s so health probes never hammer Ollama."""
    cached = cache.get(AI_CACHE_KEY)
    if cached is not None:
        return cached
    ai = settings.AI
    status = {"provider": ai["PROVIDER"], "reachable": False, "chatModel": None}
    if ai["PROVIDER"] == "fake":
        status.update(reachable=True, chatModel="fake")
    else:
        try:
            resp = requests.get(f"{ai['OLLAMA_BASE_URL'].rstrip('/')}/api/tags", timeout=2)
            resp.raise_for_status()
            names = [m.get("name", "") for m in resp.json().get("models", [])]
            status.update(
                reachable=True,
                chatModel=ai["CHAT_MODEL"],
                chatModelPulled=any(n.startswith(ai["CHAT_MODEL"]) for n in names),
                embedModelPulled=any(n.startswith(ai["EMBED_MODEL"]) for n in names),
            )
        except (requests.RequestException, ValueError) as exc:
            log.warning("healthz: AI not reachable: %s", type(exc).__name__)
    cache.set(AI_CACHE_KEY, status, AI_CACHE_SECONDS)
    return status


@require_GET
def healthz(request):
    """200 ok / 200 degraded (AI down, app still healthy) / 503 error (database down). No business data."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception:  # noqa: BLE001 - any DB failure means unhealthy
        return JsonResponse({"status": "error", "db": False}, status=503)
    ai = _ai_status()
    return JsonResponse({"status": "ok" if ai["reachable"] else "degraded", "db": True, "ai": ai})


def _wants_json(request):
    return request.path.startswith("/api/")


def permission_denied(request, exception=None):
    message = str(exception) if exception and str(exception) else "You do not have access to this page."
    if _wants_json(request):
        return JsonResponse({"error": {"code": "FORBIDDEN", "message": message, "fields": {}}}, status=403)
    return render(request, "403.html", {"message": message}, status=403)


def page_not_found(request, exception=None):
    if _wants_json(request):
        return JsonResponse({"error": {"code": "NOT_FOUND", "message": "Not found.", "fields": {}}}, status=404)
    return render(request, "404.html", status=404)


def server_error(request):
    if _wants_json(request):
        return JsonResponse(
            {"error": {"code": "SERVER_ERROR", "message": "Something went wrong. Please try again.", "fields": {}}},
            status=500,
        )
    return render(request, "500.html", status=500)
