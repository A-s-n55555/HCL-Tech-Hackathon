"""Approval matrix 2026.2 and requisition history REQ-2026-0431. Owner: M3."""
import datetime as dt
from decimal import Decimal

from django.utils import timezone

from .models import ApprovalRule, ApprovalStep, Requisition, RequisitionLine

MATRIX = [
    # min, max, sequence, auto
    ("0", "50000", [], True),
    ("50000.01", "500000", ["DEPT_HEAD"], False),
    ("500000.01", "2500000", ["DEPT_HEAD", "FIN_CONTROLLER"], False),
    ("2500000.01", None, ["DEPT_HEAD", "FIN_CONTROLLER", "CFO"], False),
]


def _at(day, hour=10):
    return timezone.make_aware(dt.datetime(2026, 11, day, hour, 0))


def seed(ctx):
    for lo, hi, seq, auto in MATRIX:
        ApprovalRule.objects.create(version="2026.2", min_value=Decimal(lo),
                                    max_value=Decimal(hi) if hi else None, approver_sequence=seq, auto_approve=auto)
    ApprovalRule.objects.create(version="2026.2", min_value=Decimal("0"), max_value=None,
                                approver_sequence=["PROC_MANAGER"], off_contract_addon=True)

    mi = ctx.org["MI-00418"]
    req = Requisition.objects.create(
        req_no="REQ-2026-0431", organization=mi, requester=ctx.user["meera"], cost_center=ctx.cost_center["CC-HYD-OPS"],
        delivery_location="Hyderabad Operations", required_by=dt.date(2026, 12, 1),
        justification="Workstations for 20 new operations analysts.", status=Requisition.Status.ORDERED,
        subtotal=Decimal("1506000"), gst=Decimal("271080"), total=Decimal("1777080"), rule_version="2026.2",
        submitted_at=_at(12), approved_at=_at(14, 11))
    Requisition.objects.filter(pk=req.pk).update(created_at=_at(12, 9))
    for sku, price in (("VL-14", 52700), ("CV-24", 8900), ("DK-C1", 7500), ("EL-T2", 6200)):
        item = ctx.items[sku]
        RequisitionLine.objects.create(requisition=req, item=item, quantity=20, unit_price=Decimal(price),
                                       line_total=Decimal(price * 20), list_unit_price=item.list_price,
                                       qty_now=20, qty_later=0)
    ApprovalStep.objects.create(requisition=req, step_no=1, approver_type="DEPT_HEAD", approver=ctx.user["suresh"],
                                decision="APPROVED", comment="OK", activated_at=_at(12), decided_at=_at(13))
    ApprovalStep.objects.create(requisition=req, step_no=2, approver_type="FIN_CONTROLLER",
                                approver=ctx.user["kavita"], decision="APPROVED", comment="Within budget",
                                activated_at=_at(13), decided_at=_at(14, 11))
    ctx.req["REQ-2026-0431"] = req
    ctx.log("procurement: approval matrix 2026.2 (5 rules), REQ-2026-0431")
