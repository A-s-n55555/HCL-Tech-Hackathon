"""Requisitions, budget check, approval route and approvals (scenarios 6-10). Owner: M3."""
import datetime as dt
from decimal import Decimal

import pytest

from apps.core.errors import DomainError
from apps.core.models import AuditLog
from apps.procurement.budget import check_budget, remaining_budget
from apps.procurement.models import ApprovalStep, Requisition
from apps.procurement.routing import compute_route
from apps.procurement.services import (create_from_cart, decide_step, prefill_requisition_from_lines,
                                       submit_requisition)
from apps.procurement.tests.fixtures import FOUR, fill_cart, header


def _submitted_four(m3):
    fill_cart(m3.user["rohan"], FOUR)
    req = create_from_cart(m3.user["rohan"], header(m3.cc_pun))
    return submit_requisition(req, m3.user["rohan"])


# ------------------------------------------------------------------ budget (I-30)

def test_remaining_budget(m3):
    assert remaining_budget(m3.cc_pun) == Decimal("1850000")


def test_budget_check(m3):
    """Scenario 6: REQ-2026-0457 leaves 3,44,000 on CC-PUN-IT; route Dept head then Finance controller."""
    fill_cart(m3.user["rohan"], FOUR)
    req = create_from_cart(m3.user["rohan"], header(m3.cc_pun))
    assert req.req_no == "REQ-2026-0457" and req.status == "DRAFT"
    assert (req.subtotal, req.gst, req.total) == (Decimal("1506000"), Decimal("271080"), Decimal("1777080"))
    check = check_budget(m3.cc_pun, req.subtotal)
    assert (check.remaining_before, check.remaining_after, check.ok) == (Decimal("1850000"), Decimal("344000"), True)
    req = submit_requisition(req, m3.user["rohan"])
    steps = list(req.steps.order_by("step_no"))
    assert [s.approver.name for s in steps] == ["Suresh Menon", "Kavita Rao"]
    assert [s.decision for s in steps] == ["PENDING", "WAITING"]


def test_budget_block(m3):
    """Scenario 7: 40 laptops (21,08,000) exceed 18,50,000 -> blocked, nothing saved."""
    fill_cart(m3.user["rohan"], [("VL-14", 40)])
    before = Requisition.objects.count()
    with pytest.raises(DomainError) as e:
        create_from_cart(m3.user["rohan"], header(m3.cc_pun))
    assert e.value.code == "BUDGET_EXCEEDED"
    assert e.value.message == "INR 21,08,000 exceeds the remaining budget of INR 18,50,000 for CC-PUN-IT."
    assert Requisition.objects.count() == before


def test_required_by_must_be_after_today(m3):
    fill_cart(m3.user["rohan"], [("EL-T2", 4)])
    with pytest.raises(DomainError) as e:
        create_from_cart(m3.user["rohan"], header(m3.cc_pun, required_by=dt.date(2026, 11, 25)))
    assert e.value.code == "VALIDATION_ERROR"


def test_cost_center_of_other_company_refused(m3):
    from apps.core.models import CostCenter
    fill_cart(m3.user["rohan"], [("EL-T2", 4)])
    with pytest.raises(DomainError) as e:
        create_from_cart(m3.user["rohan"], header(CostCenter.objects.get(code="CC-SUR-ADM")))
    assert e.value.status == 404


# ------------------------------------------------------------------ route (PH-D2)

@pytest.mark.parametrize("value, steps, auto", [
    ("26400", [], True),
    ("50000", [], True),
    ("50000.01", ["DEPT_HEAD"], False),
    ("500000", ["DEPT_HEAD"], False),
    ("500000.01", ["DEPT_HEAD", "FIN_CONTROLLER"], False),
    ("2500000", ["DEPT_HEAD", "FIN_CONTROLLER"], False),
    ("2500000.01", ["DEPT_HEAD", "FIN_CONTROLLER", "CFO"], False),
])
def test_route_bands(m3, value, steps, auto):
    route = compute_route(m3.meridian, Decimal(value))
    assert route.steps == steps and route.auto_approve is auto and route.rule_version == "2026.2"


def test_route_off_contract_adds_procurement_manager(m3):
    small = compute_route(m3.meridian, Decimal("20000"), has_off_contract=True)
    assert small.steps == ["PROC_MANAGER"] and not small.auto_approve
    big = compute_route(m3.meridian, Decimal("1506000"), has_off_contract=True)
    assert big.steps == ["DEPT_HEAD", "FIN_CONTROLLER", "PROC_MANAGER"]


# ------------------------------------------------------------------ approvals (PH-D3, PH-D4, PH-E1)

def test_sequential_then_po(m3):
    """Scenario 8: two sequential approvals -> PO-MI-26-00795, budget committed, decisions stored."""
    req = _submitted_four(m3)
    step1, step2 = req.steps.order_by("step_no")
    with pytest.raises(DomainError) as e:  # step 2 is not active yet
        decide_step(step2, m3.user["kavita"], "APPROVE")
    assert e.value.status == 409
    decide_step(step1, m3.user["suresh"], "APPROVE", "OK")
    req.refresh_from_db()
    assert req.status == "SUBMITTED" and not req.purchase_orders.exists()
    step2.refresh_from_db()
    assert step2.decision == "PENDING"
    decide_step(step2, m3.user["kavita"], "APPROVE", "Within budget")
    req.refresh_from_db()
    po = req.purchase_orders.get()
    assert req.status == "ORDERED" and po.po_no == "PO-MI-26-00795" and po.total == Decimal("1777080")
    m3.cc_pun.refresh_from_db()
    assert m3.cc_pun.spent == Decimal("4656000")  # 31,50,000 + 15,06,000
    assert ApprovalStep.objects.filter(requisition=req, decided_at__isnull=False).count() == 2
    events = set(AuditLog.objects.filter(organization=m3.meridian).values_list("event", flat=True))
    assert {"REQ_SUBMITTED", "APPROVAL_DECISION", "PO_ISSUED", "BUDGET_COMMITTED"} <= events


def test_wrong_approver_refused(m3):
    req = _submitted_four(m3)
    with pytest.raises(DomainError) as e:
        decide_step(req.steps.get(step_no=1), m3.user["kavita"], "APPROVE")
    assert e.value.status == 403


def test_reject_requires_reason(m3):
    """Scenario 9."""
    step1 = _submitted_four(m3).steps.get(step_no=1)
    with pytest.raises(DomainError) as e:
        decide_step(step1, m3.user["suresh"], "REJECT", "  ")
    assert e.value.code == "REASON_REQUIRED"
    decide_step(step1, m3.user["suresh"], "REJECT", "Use the Q1 budget")
    assert Requisition.objects.get(pk=step1.requisition_id).status == "REJECTED"


def test_self_approval_blocked(m3):
    req = _submitted_four(m3)
    with pytest.raises(DomainError) as e:
        decide_step(req.steps.get(step_no=1), m3.user["rohan"], "APPROVE")
    assert e.value.code == "SELF_APPROVAL"


def test_decide_twice_409(m3):
    step1 = _submitted_four(m3).steps.get(step_no=1)
    decide_step(step1, m3.user["suresh"], "APPROVE", "OK")
    with pytest.raises(DomainError) as e:
        decide_step(step1, m3.user["suresh"], "APPROVE", "again")
    assert e.value.code == "INVALID_STATE" and e.value.status == 409


def test_auto_approve_creates_po(m3):
    """Scenario 10: 4 ErgoLite chairs (26,400) -> auto-approved, PO without any approver."""
    fill_cart(m3.user["rohan"], [("EL-T2", 4)])
    req = submit_requisition(create_from_cart(m3.user["rohan"], header(m3.cc_pun)), m3.user["rohan"])
    assert req.subtotal == Decimal("26400")
    assert req.status == "ORDERED" and req.steps.count() == 0
    assert req.purchase_orders.get().po_no == "PO-MI-26-00795"


def test_send_back_and_resubmit(m3):
    req = _submitted_four(m3)
    decide_step(req.steps.get(step_no=1), m3.user["suresh"], "SEND_BACK", "Add the delivery contact")
    req.refresh_from_db()
    assert req.status == "SENT_BACK"
    req = submit_requisition(req, m3.user["rohan"])
    assert req.status == "SUBMITTED" and req.steps.get(step_no=1).decision == "PENDING"


def test_cart_cleared_after_requisition(m3):
    from apps.catalog.cart import get_cart_summary
    fill_cart(m3.user["rohan"], FOUR)
    create_from_cart(m3.user["rohan"], header(m3.cc_pun))
    assert get_cart_summary(m3.user["rohan"]).lines == []


def test_split_delivery_stored_on_line(m3):
    fill_cart(m3.user["rohan"], FOUR)
    req = create_from_cart(m3.user["rohan"], header(m3.cc_pun))
    chair = req.lines.get(item__sku="EL-T2")
    assert (chair.qty_now, chair.qty_later, chair.later_date) == (12, 8, dt.date(2026, 12, 5))


# ------------------------------------------------------------------ I-31 prefill (AI-A "Add all to requisition")

def test_prefill_prices_from_contract(m3):
    req = prefill_requisition_from_lines(m3.user["rohan"], [("VL-14", 20), ("CV-24", 20)])
    assert req.status == "DRAFT" and req.source == "AI_A"
    assert req.lines.get(item__sku="VL-14").unit_price == Decimal("52700")  # tier price, never a client price
    assert req.subtotal == Decimal("1232000")


def test_prefill_refuses_item_not_on_contract(m3):
    from apps.catalog.models import CatalogItem
    zenith_missing = CatalogItem.objects.exclude(contract_prices__organization=m3.zenith).first()
    with pytest.raises(DomainError) as e:
        prefill_requisition_from_lines(m3.user["anand"], [(zenith_missing.sku, 1)])
    assert e.value.status == 404


# ------------------------------------------------------------------ pages

def test_requisition_pages_flow(m3, login_as):
    """End to end through the HTML forms: create -> submit -> approve x2 -> PO."""
    c = login_as(m3.user["rohan"])
    fill_cart(m3.user["rohan"], FOUR)
    assert "3,44,000" in c.get("/requisitions/new/").content.decode()  # budget preview before saving
    r = c.post("/requisitions/new/", {"cost_center": m3.cc_pun.pk, "delivery_location": "Pune Delivery Center",
                                      "required_by": "2026-12-16", "justification": "New 20-seat center"})
    assert r.status_code == 302
    req = Requisition.objects.get(req_no="REQ-2026-0457")
    page = c.get(f"/requisitions/{req.pk}/").content.decode()
    assert "3,44,000" in page and "Suresh Menon" in page and "Kavita Rao" in page
    r = c.post(f"/requisitions/{req.pk}/submit/", follow=True)
    assert "Waiting for step 1 of 2" in r.content.decode()

    c = login_as(m3.user["suresh"])
    assert "REQ-2026-0457" in c.get("/requisitions/approvals/").content.decode()
    step = req.steps.get(step_no=1)
    c.post(f"/requisitions/approvals/{step.pk}/decide/", {"decision": "REJECT", "comment": ""})
    step.refresh_from_db()
    assert step.decision == "PENDING"  # reason required
    c.post(f"/requisitions/approvals/{step.pk}/decide/", {"decision": "APPROVE", "comment": "OK"})

    c = login_as(m3.user["kavita"])
    step2 = req.steps.get(step_no=2)
    r = c.post(f"/requisitions/approvals/{step2.pk}/decide/", {"decision": "APPROVE", "comment": ""}, follow=True)
    assert "PO-MI-26-00795 issued" in r.content.decode()
    r = c.post(f"/requisitions/approvals/{step2.pk}/decide/", {"decision": "APPROVE", "comment": ""})
    assert r.status_code == 409


def test_budget_block_page(m3, login_as):
    c = login_as(m3.user["rohan"])
    fill_cart(m3.user["rohan"], [("VL-14", 40)])
    r = c.post("/requisitions/new/", {"cost_center": m3.cc_pun.pk, "delivery_location": "Pune",
                                      "required_by": "2026-12-16", "justification": "x"})
    assert r.status_code == 200 and "exceeds the remaining budget of INR 18,50,000" in r.content.decode()
    assert not Requisition.objects.filter(requester=m3.user["rohan"]).exists()


def test_buyer_cannot_open_inbox(m3, login_as):
    assert login_as(m3.user["rohan"]).get("/requisitions/approvals/").status_code == 403


def test_cross_org_requisition_404(m3, login_as):
    req = Requisition.objects.get(req_no="REQ-2026-0431")  # Meridian
    assert login_as(m3.user["anand"]).get(f"/requisitions/{req.pk}/").status_code == 404


def test_pending_company_cannot_create(m3, login_as):
    m3.meridian.status = "PENDING"
    m3.meridian.save()
    assert login_as(m3.user["rohan"]).get("/requisitions/new/").status_code == 403
