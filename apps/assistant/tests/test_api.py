"""AI-A page and JSON endpoints: auth, validation, session follow-ups, the I-31 feature flag."""
import json
import sys
import types

import pytest

URL = "/api/ai/assistant/"


def post(client, url, body):
    return client.post(url, data=json.dumps(body), content_type="application/json")


def test_page_for_buyers_only(client, demo):
    assert client.get("/assistant/").status_code == 302
    client.force_login(demo.finance)
    assert client.get("/assistant/").status_code == 403


def test_page_renders_with_examples_and_requisition_button(buyer_client):
    # M3's I-31 (procurement.services.prefill_requisition_from_lines) is merged, so the button is shown.
    page = buyer_client.get("/assistant/")
    assert page.status_code == 200 and b"20-seat delivery center" in page.content
    assert b"CC-PUN-IT" in page.content and b"add-to-requisition" in page.content


def test_ask_requires_login_and_buyer(client, demo):
    assert post(client, URL, {"message": "20 laptops"}).status_code == 401
    client.force_login(demo.finance)
    assert post(client, URL, {"message": "20 laptops"}).status_code == 403


@pytest.mark.parametrize("body, status, code", [
    ("not json", 400, "BAD_REQUEST"), ({"message": ""}, 422, "VALIDATION_ERROR"),
    ({"message": "x" * 2001}, 422, "VALIDATION_ERROR"), ({"text": "20 laptops"}, 422, "VALIDATION_ERROR"),
    ({"message": "20 laptops", "costCenterId": "abc"}, 404, "NOT_FOUND"),
])
def test_ask_validation(buyer_client, body, status, code):
    data = body if isinstance(body, str) else json.dumps(body)
    response = buyer_client.post(URL, data=data, content_type="application/json")
    assert response.status_code == status and response.json()["error"]["code"] == code


def test_other_company_cost_center_is_404(buyer_client, demo):
    from apps.core.models import CostCenter
    zenith_cc = CostCenter.objects.get(code="CC-SUR-ADM")
    assert post(buyer_client, URL, {"message": "20 laptops", "costCenterId": zenith_cc.pk}).status_code == 404


def test_ask_20_seat_over_http(buyer_client, demo):
    data = post(buyer_client, URL, {"message": "We need 20 laptops and 20 monitors", "costCenterId": demo.cc_pun.pk}).json()
    assert data["orderSubtotal"] == 1054000 + 178000 and data["budgetSource"] == "COST_CENTER"
    assert isinstance(data["interactionId"], int)


def test_session_follow_up_and_new_conversation(buyer_client):
    assert post(buyer_client, URL, {"message": "Order paper for the Pune office"}).json()["clarifyingQuestion"]
    follow = post(buyer_client, URL, {"message": "10 boxes"}).json()
    assert follow["recommendations"][0]["sku"] == "PP-A4"
    fresh = post(buyer_client, URL, {"message": "10 boxes", "newConversation": True}).json()
    assert fresh["clarifyingQuestion"].startswith("What would you like to buy")


def test_add_to_requisition_with_real_i31(buyer_client, demo):
    """Integration with M3: a DRAFT requisition priced again from the contract (client prices never trusted)."""
    from decimal import Decimal

    from apps.procurement.models import Requisition

    assert post(buyer_client, URL + "add-to-requisition/", {}).status_code == 409  # nothing recommended yet
    post(buyer_client, URL, {"message": "20 laptops"})
    response = post(buyer_client, URL + "add-to-requisition/", {})
    assert response.status_code == 200
    data = response.json()
    req = Requisition.objects.get(pk=data["requisitionId"])
    assert data["reqNo"] == req.req_no == "REQ-2026-0457" and data["url"] == f"/requisitions/{req.pk}/"
    assert req.status == "DRAFT" and req.source == "AI_A" and req.requester.email == "rohan.mehta@meridian-ind.example"
    line = req.lines.get()
    assert line.item.sku == "VL-14" and line.quantity == 20 and line.unit_price == Decimal("52700.00")


@pytest.fixture
def fake_i31(monkeypatch):
    calls = []
    module = types.ModuleType("apps.procurement.services")

    def prefill_requisition_from_lines(user, lines, *, source="AI_A"):
        calls.append((user.email, lines, source))
        return types.SimpleNamespace(pk=57, req_no="REQ-2026-0457")

    module.prefill_requisition_from_lines = prefill_requisition_from_lines
    monkeypatch.setitem(sys.modules, "apps.procurement.services", module)
    return calls


def test_add_to_requisition_calls_i31_with_last_lines(buyer_client, fake_i31):
    assert b"add-to-requisition" in buyer_client.get("/assistant/").content
    assert post(buyer_client, URL + "add-to-requisition/", {}).status_code == 409  # nothing recommended yet
    post(buyer_client, URL, {"message": "20 laptops and 20 monitors"})
    data = post(buyer_client, URL + "add-to-requisition/", {}).json()
    assert data["reqNo"] == "REQ-2026-0457" and data["url"].startswith("/requisitions/")
    assert fake_i31 == [("rohan.mehta@meridian-ind.example", [("VL-14", 20), ("CV-24", 20)], "AI_A")]
