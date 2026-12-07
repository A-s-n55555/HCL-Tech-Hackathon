"""Requisition and approval pages. Owner: M3."""
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods, require_POST

from apps.catalog.cart import get_cart_summary
from apps.core.errors import DomainError
from apps.core.permissions import active_company_required, role_required
from apps.core.tenancy import get_for_org_or_404

from . import routing
from .budget import check_budget
from .forms import DecisionForm, RequisitionForm
from .models import ApprovalStep, Requisition
from .services import create_from_cart, decide_step, submit_requisition


@role_required("BUYER")
def requisition_list(request):
    reqs = (Requisition.objects.for_org(request.user.organization).filter(requester=request.user)
            .select_related("cost_center"))
    return render(request, "procurement/requisition_list.html", {"reqs": reqs})


@role_required("BUYER")
@active_company_required
@require_http_methods(["GET", "POST"])
def create_requisition(request):
    cart = get_cart_summary(request.user)
    if not cart.lines:
        messages.info(request, "Your cart is empty. Add items before creating a requisition.")
        return redirect("catalog:list")
    form = RequisitionForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        try:
            req = create_from_cart(request.user, form.cleaned_data)
        except DomainError as e:
            messages.error(request, e.message)
        else:
            messages.success(request, f"{req.req_no} created as a draft. Check the budget and route, then submit.")
            return redirect("procurement:detail", pk=req.pk)
    preview = None
    cc = form.cleaned_data.get("cost_center") if form.is_bound and form.is_valid() else request.user.cost_center
    if cc:
        route, people = routing.preview(request.user.organization, cart.subtotal, False, cc, request.user)
        preview = {"cc": cc, "check": check_budget(cc, cart.subtotal), "route": route, "people": people}
    return render(request, "procurement/requisition_form.html", {"form": form, "cart": cart, "preview": preview})


def _safe_next(request):
    """Return to the page the form came from, but only to a path on this site."""
    nxt = request.POST.get("next") or ""
    return nxt if nxt.startswith("/") and not nxt.startswith("//") else "procurement:inbox"


def _can_view(user, req):
    if req.requester_id == user.pk or user.role in ("ADMIN", "FINANCE"):
        return True
    return req.steps.filter(approver=user).exists()


@role_required()
def requisition_detail(request, pk):
    req = get_for_org_or_404(Requisition,
                             request.user.organization, pk=pk)
    if not _can_view(request.user, req):
        raise PermissionDenied("You do not have access to this requisition.")
    check = check_budget(req.cost_center, req.subtotal)
    route, people = routing.preview(req.organization, req.subtotal, req.has_off_contract, req.cost_center,
                                    req.requester)
    steps = req.steps.select_related("approver")
    my_step = steps.filter(approver=request.user, decision=ApprovalStep.Decision.PENDING).first()
    po = req.purchase_orders.first() if hasattr(req, "purchase_orders") else None
    return render(request, "procurement/requisition_detail.html", {
        "req": req, "lines": req.lines.select_related("item"), "check": check, "route": route, "people": people,
        "steps": steps, "my_step": my_step, "decision_form": DecisionForm(), "po": po,
        "current_step": steps.filter(decision=ApprovalStep.Decision.PENDING).first(),
        "editable": req.status in (Requisition.Status.DRAFT, Requisition.Status.SENT_BACK)})


@role_required("BUYER")
@active_company_required
@require_POST
def submit_requisition_view(request, pk):
    req = get_for_org_or_404(Requisition, request.user.organization, pk=pk)
    try:
        req = submit_requisition(req, request.user)
    except DomainError as e:
        messages.error(request, e.message)
        return redirect("procurement:detail", pk=pk)
    if req.status == Requisition.Status.ORDERED:
        po = req.purchase_orders.first()
        messages.success(request, f"Auto-approved (up to INR 50,000 on contract). {po.po_no} issued.")
    else:
        messages.success(request, f"Submitted. Waiting for step 1 of {req.steps.count()}.")
    return redirect("procurement:detail", pk=pk)


@role_required("APPROVER", "MANAGER")
def approvals_inbox(request):
    org = request.user.organization
    pending = (ApprovalStep.objects.filter(approver=request.user, decision=ApprovalStep.Decision.PENDING,
                                           requisition__organization=org)
               .select_related("requisition", "requisition__requester", "requisition__cost_center")
               .order_by("activated_at"))
    rows = [{"step": s, "req": s.requisition, "check": check_budget(s.requisition.cost_center, s.requisition.subtotal),
             "of": s.requisition.steps.count()} for s in pending]
    decided = (ApprovalStep.objects.filter(approver=request.user, requisition__organization=org)
               .exclude(decision__in=[ApprovalStep.Decision.PENDING, ApprovalStep.Decision.WAITING])
               .select_related("requisition").order_by("-decided_at")[:10])
    return render(request, "procurement/approvals_inbox.html", {"rows": rows, "decided": decided,
                                                                 "form": DecisionForm()})


@role_required("APPROVER", "MANAGER", "BUYER")
@require_POST
def decide_view(request, step_id):
    step = ApprovalStep.objects.select_related("requisition").filter(
        pk=step_id, requisition__organization=request.user.organization).first()
    if step is None:
        raise Http404("Not found.")
    form = DecisionForm(request.POST)
    if not form.is_valid():
        for errs in form.errors.values():
            messages.error(request, " ".join(errs))
        return redirect(_safe_next(request))
    try:
        decide_step(step, request.user, form.cleaned_data["decision"], form.cleaned_data["comment"])
    except DomainError as e:
        if e.status == 403:
            raise PermissionDenied(e.message)
        if e.status == 409:
            return render(request, "403.html", {"message": e.message, "title": "Not allowed now"}, status=409)
        messages.error(request, e.message)
        return redirect("procurement:inbox")
    req = Requisition.objects.get(pk=step.requisition_id)
    decision = form.cleaned_data["decision"]
    if decision == "APPROVE":
        po = req.purchase_orders.first()
        msg = f"Approved. {po.po_no} issued." if po else f"Approved. {req.req_no} moves to the next approver."
    elif decision == "REJECT":
        msg = f"{req.req_no} rejected."
    else:
        msg = f"{req.req_no} sent back to the requester."
    messages.success(request, msg)
    return redirect("procurement:inbox")
