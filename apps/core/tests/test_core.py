"""Core utility tests (I-01..I-05). Owner: M1."""
import datetime as dt
from decimal import Decimal

import pytest
from django.core.management import call_command
from django.http import Http404

from apps.core import clock
from apps.core.audit import audit
from apps.core.models import AuditLog, CostCenter, Organization, User
from apps.core.money import format_inr, gst_for, money, to_json_amount
from apps.core.numbering import next_number
from apps.core.tenancy import get_for_org_or_404


def test_money_rounding():
    assert money("2.005") == Decimal("2.01")  # half-up, not banker's rounding
    assert money("2.004") == Decimal("2.00")
    assert money(0.1) == Decimal("0.10")
    assert money("15,06,000") == Decimal("1506000.00")
    assert gst_for(Decimal("1506000")) == Decimal("271080.00")
    assert to_json_amount(Decimal("1506000.00")) == 1506000
    assert isinstance(to_json_amount(Decimal("1506000.00")), int)
    assert to_json_amount(Decimal("87792.50")) == 87792.5


def test_inr_format():
    assert format_inr(1506000) == "15,06,000"
    assert format_inr(Decimal("1777080.00")) == "17,77,080"
    assert format_inr(94000) == "94,000"
    assert format_inr(450) == "450"
    assert format_inr(Decimal("87792.5")) == "87,792.50"
    assert format_inr(-3000) == "-3,000"
    assert format_inr(25000000) == "2,50,00,000"


def test_inr_template_filter():
    from django.template import Context, Template

    assert Template("{{ v|inr }}").render(Context({"v": Decimal("1722092")})) == "17,22,092"


def test_next_number_sequence(demo):
    assert next_number("PO-MI-26", "PO-MI-26-{n:05d}") == "PO-MI-26-00795"
    assert next_number("PO-MI-26", "PO-MI-26-{n:05d}") == "PO-MI-26-00796"
    assert next_number("REQ-2026", "REQ-2026-{n:04d}") == "REQ-2026-0457"
    assert next_number("GRN-26", "GRN-26-{n:04d}") == "GRN-26-0220"
    assert next_number("NEW-KEY", "N-{n}") == "N-1"


def test_demo_date_clock(settings):
    settings.PROCUREHUB = {**settings.PROCUREHUB, "DEMO_DATE": "2026-11-25"}
    assert clock.today() == dt.date(2026, 11, 25)
    assert clock.now().date() == dt.date(2026, 11, 25)
    assert clock.now().tzinfo is not None
    settings.PROCUREHUB = {**settings.PROCUREHUB, "DEMO_DATE": ""}
    assert clock.today() != dt.date(1900, 1, 1)  # real date


def test_cross_org_404(demo):
    meridian, zenith = demo.org["MI-00418"], demo.org["ZT-00207"]
    pune = demo.cost_center["CC-PUN-IT"]
    assert get_for_org_or_404(CostCenter, meridian, pk=pune.pk) == pune
    with pytest.raises(Http404):
        get_for_org_or_404(CostCenter, zenith, pk=pune.pk)
    with pytest.raises(Http404):
        get_for_org_or_404(CostCenter, None, pk=pune.pk)
    assert set(CostCenter.objects.for_org(zenith).values_list("code", flat=True)) == {"CC-SUR-ADM"}
    assert CostCenter.objects.for_org(None).count() == 0


def test_audit_masks_pii_and_is_append_only(demo):
    entry = audit(demo.user["rohan"], demo.org["MI-00418"], "TEST_EVENT", demo.org["MI-00418"],
                  {"gstin": "36ABCDE1234F1Z5", "note": "call 9876543210 or rohan.mehta@meridian-ind.example"})
    assert entry.object_type == "organization" and entry.object_id == "MI-00418"
    assert "ABCDE1234F" not in entry.data["gstin"]
    assert "9876543210" not in entry.data["note"]
    assert "rohan.mehta@" not in entry.data["note"]
    with pytest.raises(RuntimeError):
        entry.save()
    with pytest.raises(RuntimeError):
        entry.delete()
    assert AuditLog.objects.for_org(demo.org["ZT-00207"]).filter(event="TEST_EVENT").count() == 0


def test_seed_values(demo):
    meridian = demo.org["MI-00418"]
    pune = demo.cost_center["CC-PUN-IT"]
    assert meridian.payment_terms_days == 30 and demo.org["ZT-00207"].payment_terms_days == 45
    assert pune.annual_budget - pune.spent == Decimal("1850000.00")
    assert pune.head == demo.user["suresh"]
    assert User.objects.for_org(meridian).count() == 8
    assert demo.user["kavita"].approver_type == "FIN_CONTROLLER"


def test_seed_demo_command_reset(db):
    call_command("seed_demo", "--reset", "--only", "core")
    call_command("seed_demo", "--reset", "--only", "core")  # idempotent with --reset
    assert Organization.objects.count() == 2
    assert User.objects.count() == 9


def test_approver_requires_type(demo):
    from django.db import IntegrityError, transaction

    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.create_user(email="x@meridian-ind.example", password="Demo@1234", name="X",
                                 role="APPROVER", approver_type="", organization=demo.org["MI-00418"])


def test_healthz(client, db):
    r = client.get("/healthz/")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok" and body["db"] is True and body["ai"]["provider"] == "fake"


def test_healthz_degraded_when_ai_down(client, db, settings):
    from django.core.cache import cache

    cache.clear()
    settings.AI = {**settings.AI, "PROVIDER": "ollama", "OLLAMA_BASE_URL": "http://127.0.0.1:9"}
    r = client.get("/healthz/")
    assert r.status_code == 200
    assert r.json()["status"] == "degraded" and r.json()["ai"]["reachable"] is False
    cache.clear()
