"""AI-A JSON endpoints (owner M2): POST /api/ai/assistant/ and /api/ai/assistant/add-to-requisition/."""
import json

from django.http import Http404, JsonResponse
from django.views.decorators.http import require_POST

from apps.core.errors import DomainError
from apps.core.models import CostCenter
from apps.core.permissions import active_company_required, api_error, role_required
from apps.core.templatetags.nav import nav_url
from apps.core.tenancy import get_for_org_or_404

from .services import MAX_MESSAGE_CHARS, run_assistant
from .views import requisition_prefill_available

SESSION_KEY = "ai_a"


def _json_body(request):
    try:
        body = json.loads(request.body or b"")
    except ValueError:
        return None
    return body if isinstance(body, dict) else None


@require_POST
@role_required("BUYER")
@active_company_required
def ask(request):
    body = _json_body(request)
    if body is None:
        return api_error("BAD_REQUEST", "Request body must be JSON.", 400)
    message = body.get("message")
    if not isinstance(message, str) or not message.strip() or len(message) > MAX_MESSAGE_CHARS:
        return api_error("VALIDATION_ERROR", "Describe what you need.", 422,
                         {"message": f"Enter 1 to {MAX_MESSAGE_CHARS} characters."})
    cost_center = None
    if body.get("costCenterId") not in (None, ""):
        try:
            cost_center = get_for_org_or_404(CostCenter, request.user.organization, pk=int(body["costCenterId"]))
        except (Http404, TypeError, ValueError):
            return api_error("NOT_FOUND", "Not found.", 404)
    state = dict(request.session.get(SESSION_KEY) or {})
    if body.get("newConversation"):
        state = {}
    response = run_assistant(request.user, message, cost_center=cost_center, session_state=state)
    request.session[SESSION_KEY] = state
    return JsonResponse(response)


@require_POST
@role_required("BUYER")
@active_company_required
def add_to_requisition(request):
    """P1: draft requisition from the last recommendation (M3's I-31 prices it again from the contract)."""
    if not requisition_prefill_available():
        return api_error("INVALID_STATE", "Add to requisition is not available yet.", 409)
    lines = (request.session.get(SESSION_KEY) or {}).get("lines") or []
    if not lines:
        return api_error("INVALID_STATE", "Ask the assistant for a recommendation first.", 409)
    from apps.procurement.services import prefill_requisition_from_lines

    try:
        requisition = prefill_requisition_from_lines(request.user, [(sku, int(qty)) for sku, qty in lines],
                                                     source="AI_A")
    except DomainError as exc:
        return api_error(exc.code, exc.message, exc.status, exc.fields)
    url = nav_url("procurement:detail", requisition.pk)
    if url == "#":
        url = nav_url("procurement:list")
    if url == "#":  # M3's URL names not merged yet: the app is mounted at /requisitions/
        url = "/requisitions/"
    return JsonResponse({"requisitionId": requisition.pk, "reqNo": getattr(requisition, "req_no", ""), "url": url})
