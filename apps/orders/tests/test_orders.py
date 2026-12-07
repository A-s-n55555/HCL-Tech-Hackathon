"""Purchase orders and goods receipts (scenario 11, PH-E1..E4). Owner: M3."""
import datetime as dt

import pytest

from apps.core.errors import DomainError
from apps.orders.models import PurchaseOrder
from apps.orders.services import issue_po, line_progress, received_qty, record_receipt
from apps.procurement.services import create_from_cart, decide_step, submit_requisition
from apps.procurement.tests.fixtures import fill_cart, header


@pytest.fixture
def chair_po(m3):
    """20 chairs (1,24,000): one Department-head approval, then the PO."""
    fill_cart(m3.user["rohan"], [("EL-T2", 20)])
    req = submit_requisition(create_from_cart(m3.user["rohan"], header(m3.cc_pun)), m3.user["rohan"])
    decide_step(req.steps.get(), m3.user["suresh"], "APPROVE", "ok")
    return req.purchase_orders.get()


def test_po_issue_idempotent(m3, chair_po):
    again = issue_po(chair_po.requisition)
    assert again.pk == chair_po.pk and PurchaseOrder.objects.filter(requisition=chair_po.requisition).count() == 1
    m3.cc_pun.refresh_from_db()
    assert str(m3.cc_pun.spent) == "3274000.00"  # committed once: 31,50,000 + 1,24,000


def test_partial_grn_backorder(m3, chair_po):
    """Scenario 11: receive 12 of 20 chairs -> Partly received, 8 on backorder, GRN number."""
    line = chair_po.lines.get()
    assert line.promised_date == dt.date(2026, 12, 5)  # split-delivery date carried onto the PO
    grn = record_receipt(chair_po, m3.user["rohan"], {line.pk: (12, 0)})
    chair_po.refresh_from_db()
    assert grn.grn_no == "GRN-26-0220" and chair_po.status == "PARTLY_RECEIVED"
    assert line_progress(chair_po)[0]["open"] == 8


def test_over_receipt_blocked(m3, chair_po):
    line = chair_po.lines.get()
    record_receipt(chair_po, m3.user["rohan"], {line.pk: (12, 0)})
    with pytest.raises(DomainError) as e:
        record_receipt(chair_po, m3.user["rohan"], {line.pk: (9, 0)})
    assert e.value.code == "OVER_RECEIPT" and "Only 8" in e.value.message
    record_receipt(chair_po, m3.user["rohan"], {line.pk: (8, 0)})
    chair_po.refresh_from_db()
    assert chair_po.status == "RECEIVED"


def test_damaged_stays_open(m3, chair_po):
    line = chair_po.lines.get()
    record_receipt(chair_po, m3.user["rohan"], {line.pk: (20, 2)})
    chair_po.refresh_from_db()
    assert received_qty(line) == 18
    assert chair_po.status == "PARTLY_RECEIVED" and line_progress(chair_po)[0]["open"] == 2


def test_seeded_history(m3):
    po = PurchaseOrder.objects.get(po_no="PO-MI-26-00794")
    rows = {r["line"].item.sku: r for r in line_progress(po)}
    assert rows["EL-T2"]["accepted"] == 12 and rows["EL-T2"]["open"] == 8
    assert rows["EL-T2"]["expected"] == dt.date(2026, 12, 5)  # revised from 28 Nov
    assert all(rows[s]["open"] == 0 for s in ("VL-14", "CV-24", "DK-C1"))


def test_grn_page(m3, chair_po, login_as):
    c = login_as(m3.user["rohan"])
    line = chair_po.lines.get()
    r = c.post(f"/purchase-orders/{chair_po.pk}/receive/", {f"line-{line.pk}-received": "12",
                                                             f"line-{line.pk}-damaged": "0"}, follow=True)
    body = r.content.decode()
    assert "GRN-26-0220" in body and "8 unit(s) on backorder" in body
    assert c.get("/purchase-orders/").status_code == 200


def test_po_cross_org_404(m3, login_as):
    po = PurchaseOrder.objects.get(po_no="PO-MI-26-00794")
    assert login_as(m3.user["anand"]).get(f"/purchase-orders/{po.pk}/").status_code == 404
