"""Requisition and approval services. Owner: M3. All business rules live here, not in views."""
import datetime as dt

from django.db import transaction

from decimal import Decimal

from apps.catalog.cart import CartLine, CartSummary, clear_cart, get_cart_summary
from apps.catalog.models import CatalogItem
from apps.catalog.pricing import NotOnContract, get_tier_price
from apps.catalog.stock import split_delivery, stock_status
from apps.core import clock
from apps.core.audit import audit
from apps.core.errors import DomainError
from apps.core.money import format_inr, gst_for, money
from apps.core.numbering import next_number

from .budget import check_budget
from .models import ApprovalStep, Requisition, RequisitionLine
from .routing import compute_route, resolve_approver
from .signals import requisition_approved

Status = Requisition.Status
Decision = ApprovalStep.Decision


def _budget_error(cost_center, subtotal, check):
    return DomainError("BUDGET_EXCEEDED",
                       f"INR {format_inr(subtotal)} exceeds the remaining budget of INR "
                       f"{format_inr(check.remaining_before)} for {cost_center.code}.")


def _validate_header(user, data):
    cc = data["cost_center"]
    if cc.organization_id != user.organization_id:
        raise DomainError("NOT_FOUND", "Not found.", status=404)
    if data["required_by"] <= clock.today():
        raise DomainError("VALIDATION_ERROR", "Required-by date must be after today.",
                          fields={"required_by": "Choose a date after today."})


@transaction.atomic
def _create(user, summary, data, source):
    _validate_header(user, data)
    if not summary.lines:
        raise DomainError("VALIDATION_ERROR", "Your cart is empty. Add items first.")
    cc = data["cost_center"]
    check = check_budget(cc, summary.subtotal)
    if not check.ok:
        raise _budget_error(cc, summary.subtotal, check)
    year = clock.today().year
    req = Requisition.objects.create(
        req_no=next_number(f"REQ-{year}", f"REQ-{year}-{{n:04d}}"), organization=user.organization,
        requester=user, cost_center=cc, delivery_location=data["delivery_location"],
        required_by=data["required_by"], justification=data["justification"], subtotal=summary.subtotal,
        gst=summary.gst, total=summary.total, source=source)  # rule_version is set on submission
    for ln in summary.lines:
        RequisitionLine.objects.create(
            requisition=req, item=ln.item, quantity=ln.quantity, unit_price=ln.unit_price,
            line_total=ln.line_total, list_unit_price=ln.list_unit_price, on_contract=True,
            qty_now=ln.qty_now, qty_later=ln.qty_later, later_date=ln.later_date)
    audit(user, user.organization, "REQ_CREATED", req, {"subtotal": str(req.subtotal), "source": source})
    return req


def create_from_cart(user, data: dict) -> Requisition:
    """PH-C2: DRAFT requisition from the cart; prices frozen at creation; budget checked (PH-C3)."""
    req = _create(user, get_cart_summary(user), data, Requisition.Source.CART)
    clear_cart(user)
    return req


def price_lines(org, pairs) -> CartSummary:
    """Price (item, qty) pairs from the company's contract (I-10, I-12), like a cart summary."""
    lines = []
    for item, qty in pairs:
        unit = get_tier_price(org, item, qty)
        now_qty, later_qty, later_date = split_delivery(item, qty)
        lines.append(CartLine(item=item, quantity=qty, unit_price=unit, line_total=money(unit * qty),
                              list_unit_price=item.list_price, availability=stock_status(item),
                              qty_now=now_qty, qty_later=later_qty, later_date=later_date))
    subtotal = money(sum((ln.line_total for ln in lines), Decimal("0")))
    gst = gst_for(subtotal)
    list_subtotal = money(sum((ln.list_line_total for ln in lines), Decimal("0")))
    return CartSummary(lines=lines, subtotal=subtotal, gst=gst, total=money(subtotal + gst),
                       list_subtotal=list_subtotal, savings=money(list_subtotal - subtotal))


def prefill_requisition_from_lines(user, lines, *, source="AI_A", data=None) -> Requisition:
    """I-31: DRAFT requisition from (sku, qty) pairs, priced by I-10. Client prices are never trusted."""
    merged = {}
    for sku, qty in lines:
        qty = int(qty)
        if qty < 1:
            raise DomainError("VALIDATION_ERROR", "Quantities must be at least 1.")
        merged[sku] = merged.get(sku, 0) + qty
    pairs = []
    for sku, qty in merged.items():
        item = CatalogItem.objects.filter(sku=sku, is_active=True).first()
        if item is None:
            raise DomainError("NOT_FOUND", f"{sku} is not on your contract.", status=404)
        pairs.append((item, qty))
    try:
        summary = price_lines(user.organization, pairs)
    except NotOnContract:
        raise DomainError("NOT_FOUND", "An item is not on your contract.", status=404) from None
    if data is None:
        cc = user.cost_center or user.organization.cost_centers.order_by("id").first()
        data = {"cost_center": cc, "delivery_location": cc.name if cc else "Head office",
                "required_by": clock.today() + dt.timedelta(days=21),
                "justification": "Raised from the buying assistant."}
    return _create(user, summary, data, source)


def route_for(req: Requisition):
    return compute_route(req.organization, req.subtotal, req.has_off_contract)


@transaction.atomic
def submit_requisition(req: Requisition, user) -> Requisition:
    """PH-C3/C4/D2: budget check, route from the matrix, auto-approval up to INR 50,000 on contract."""
    req = Requisition.objects.select_for_update().get(pk=req.pk)
    if req.requester_id != user.pk:
        raise DomainError("FORBIDDEN", "Only the requester can submit this requisition.", status=403)
    if req.status not in (Status.DRAFT, Status.SENT_BACK):
        raise DomainError("INVALID_STATE", f"This requisition is {req.get_status_display().lower()}.", status=409)
    check = check_budget(req.cost_center, req.subtotal)
    if not check.ok:
        raise _budget_error(req.cost_center, req.subtotal, check)
    route = route_for(req)
    req.rule_version = route.rule_version
    req.submitted_at = clock.now()
    req.steps.all().delete()  # a re-submission after send-back starts a fresh route
    audit(user, req.organization, "REQ_SUBMITTED", req, {"route": route.steps, "rule": route.rule_version})
    if route.auto_approve:
        req.status = Status.APPROVED
        req.approved_at = clock.now()
        req.save()
        audit(None, req.organization, "REQ_AUTO_APPROVED", req, {"subtotal": str(req.subtotal)})
        requisition_approved.send(sender=Requisition, requisition=req, actor=user)
        req.refresh_from_db()
        return req
    for i, approver_type in enumerate(route.steps, start=1):
        ApprovalStep.objects.create(
            requisition=req, step_no=i, approver_type=approver_type,
            approver=resolve_approver(req.organization, approver_type, req.cost_center, req.requester),
            decision=Decision.PENDING if i == 1 else Decision.WAITING,
            activated_at=clock.now() if i == 1 else None)
    req.status = Status.SUBMITTED
    req.save()
    return req


@transaction.atomic
def decide_step(step: ApprovalStep, user, decision: str, comment: str = "") -> ApprovalStep:
    """PH-D3/D4: approve, reject (reason required) or send back; sequential; no self-approval."""
    step = ApprovalStep.objects.select_for_update().select_related("requisition").get(pk=step.pk)
    req = Requisition.objects.select_for_update().get(pk=step.requisition_id)
    comment = (comment or "").strip()
    if req.requester_id == user.pk:
        raise DomainError("SELF_APPROVAL", "You cannot approve your own requisition.", status=403)
    if step.approver_id != user.pk:
        raise DomainError("FORBIDDEN", "This step is assigned to someone else.", status=403)
    if step.decision != Decision.PENDING or req.status != Status.SUBMITTED:
        raise DomainError("INVALID_STATE", "This step has already been decided.", status=409)
    if decision not in ("APPROVE", "REJECT", "SEND_BACK"):
        raise DomainError("VALIDATION_ERROR", "Choose approve, reject or send back.")
    if decision in ("REJECT", "SEND_BACK") and not comment:
        raise DomainError("REASON_REQUIRED", "A reason is required to reject or send back.",
                          fields={"comment": "A reason is required."})

    step.decision = {"APPROVE": Decision.APPROVED, "REJECT": Decision.REJECTED,
                     "SEND_BACK": Decision.SENT_BACK}[decision]
    step.comment = comment
    step.decided_at = clock.now()
    step.save()
    audit(user, req.organization, "APPROVAL_DECISION", req,
          {"step": step.step_no, "decision": step.decision, "comment": comment})

    if decision == "REJECT":
        req.status = Status.REJECTED
        req.save()
    elif decision == "SEND_BACK":
        req.status = Status.SENT_BACK
        req.save()
    else:
        nxt = req.steps.filter(step_no__gt=step.step_no).order_by("step_no").first()
        if nxt:
            nxt.decision = Decision.PENDING
            nxt.activated_at = clock.now()
            nxt.save()
        else:
            check = check_budget(req.cost_center, req.subtotal)  # budget may have moved since submission
            if not check.ok:
                raise _budget_error(req.cost_center, req.subtotal, check)
            req.status = Status.APPROVED
            req.approved_at = clock.now()
            req.save()
            requisition_approved.send(sender=Requisition, requisition=req, actor=user)
    return step


def recompute_totals(req: Requisition):
    subtotal = money(sum(ln.line_total for ln in req.lines.all()))
    req.subtotal, req.gst = subtotal, gst_for(subtotal)
    req.total = money(req.subtotal + req.gst)
    req.save(update_fields=["subtotal", "gst", "total"])
