"""AI-A page (owner M2)."""
from django.shortcuts import render

from apps.core.models import CostCenter
from apps.core.permissions import active_company_required, role_required

EXAMPLES = [
    "We are setting up a 20-seat delivery center in Pune. Every seat needs a laptop, monitor, dock and chair. "
    "Budget is INR 16 lakh before GST and we need everything by 16 December.",
    "We need 20 headsets under INR 3,000 each.",
    "Order paper for the Pune office.",
]


def requisition_prefill_available():
    """'Add all to requisition' needs M3's I-31; the button stays hidden until it exists (feature flag)."""
    try:
        from apps.procurement.services import prefill_requisition_from_lines  # noqa: F401
    except (ImportError, AttributeError):
        return False
    return True


@role_required("BUYER")
@active_company_required
def assistant_page(request):
    org = request.user.organization
    return render(request, "assistant/assistant.html", {
        "examples": EXAMPLES,
        "cost_centers": CostCenter.objects.filter(organization=org).order_by("code"),
        "default_cc": request.user.cost_center_id,
        "can_prefill": requisition_prefill_available(),
    })
