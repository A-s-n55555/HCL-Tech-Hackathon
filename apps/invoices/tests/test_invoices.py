"""Three-way match, release and resolve (scenario 12, PH-F1..F6). Owner: M3."""
import datetime as dt
from decimal import Decimal

import pytest

from apps.core.errors import DomainError
from apps.invoices.matching import three_way_match
from apps.invoices.models import Invoice
from apps.invoices.services import record_invoice, release_invoice, resolve_invoice, summary_tiles
from apps.orders.models import PurchaseOrder


def test_three_way_match_seed(m3):
    """Scenario 12: 7731 Matched, 7742 On hold +2.0%, 7758 Matched partial."""
    got = {i.invoice_no: three_way_match(i) for i in Invoice.objects.all()}
    assert got["INV-26-7731"].status == "MATCHED"
    assert got["INV-26-7742"].status == "ON_HOLD" and got["INV-26-7742"].variance_pct == Decimal("2.00")
    assert got["INV-26-7742"].reason == "DK-C1 unit price 7,650 vs PO 7,500 (+2.0%) > 1%"
    assert got["INV-26-7758"].status == "MATCHED_PARTIAL"
    totals = dict(Invoice.objects.values_list("invoice_no", "total"))
    assert totals == {"INV-26-7731": Decimal("1453760"), "INV-26-7742": Decimal("180540"),
                      "INV-26-7758": Decimal("87792")}


def test_summary_tiles(m3):
    tiles = summary_tiles(m3.meridian)
    assert (tiles["open"], tiles["ready"], tiles["hold"]) == (Decimal("1722092"), Decimal("1541552"),
                                                              Decimal("180540"))
    assert tiles["next_due"] == dt.date(2026, 12, 23)


def test_due_date_net30(m3):
    inv = Invoice.objects.get(invoice_no="INV-26-7731")
    assert inv.due_date == inv.invoice_date + dt.timedelta(days=30) == dt.date(2026, 12, 23)


def test_release_and_release_on_hold_refused(m3):
    released = release_invoice(Invoice.objects.get(invoice_no="INV-26-7731"), m3.user["neeraj"])
    assert released.status == "RELEASED" and released.released_by == m3.user["neeraj"]
    with pytest.raises(DomainError) as e:
        release_invoice(Invoice.objects.get(invoice_no="INV-26-7742"), m3.user["neeraj"])
    assert e.value.status == 409 and "+2.0%" in e.value.message


def test_release_reruns_match(m3):
    """A stale MATCHED status in the database is not trusted: the match runs again on release."""
    inv = Invoice.objects.get(invoice_no="INV-26-7742")
    Invoice.objects.filter(pk=inv.pk).update(status="MATCHED")
    with pytest.raises(DomainError) as e:
        release_invoice(inv, m3.user["neeraj"])
    assert e.value.status == 409
    inv.refresh_from_db()
    assert inv.status != "RELEASED" and inv.released_by is None


def test_credit_note_resolves_hold(m3):
    inv = resolve_invoice(Invoice.objects.get(invoice_no="INV-26-7742"), m3.user["neeraj"], "CREDIT_NOTE",
                          "Supplier issued CN-114 for the difference")
    assert inv.status == "MATCHED" and inv.total == Decimal("177000")  # 1,50,000 + 18% GST


def test_query_supplier_keeps_hold(m3):
    inv = resolve_invoice(Invoice.objects.get(invoice_no="INV-26-7742"), m3.user["neeraj"], "QUERY_SUPPLIER",
                          "Asked Apex to confirm the contract price")
    assert inv.status == "ON_HOLD"


def test_invoice_more_than_received_held(m3):
    po = PurchaseOrder.objects.get(po_no="PO-MI-26-00794")
    chair = po.lines.get(item__sku="EL-T2")  # 12 received, 12 already invoiced (7758)
    inv = record_invoice(m3.user["neeraj"], po, "INV-26-7799", dt.date(2026, 11, 25),
                         [(chair, 8, Decimal("6200"))])
    assert inv.status == "ON_HOLD" and "only 12 received" in inv.hold_reason


def test_release_pages(m3, login_as):
    c = login_as(m3.user["neeraj"])
    page = c.get("/invoices/").content.decode()
    assert "17,22,092" in page and "15,41,552" in page and "1,80,540" in page
    hold = Invoice.objects.get(invoice_no="INV-26-7742")
    assert c.post(f"/invoices/{hold.pk}/release/").status_code == 409
    ok = Invoice.objects.get(invoice_no="INV-26-7731")
    r = c.post(f"/invoices/{ok.pk}/release/", follow=True)
    assert "Released for payment (sandbox)." in r.content.decode()


def test_buyer_cannot_open_invoices(m3, login_as):
    assert login_as(m3.user["rohan"]).get("/invoices/").status_code == 403
