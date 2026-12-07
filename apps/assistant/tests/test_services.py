"""run_assistant (I-41) against the brief's AI-A scenarios, the guard and every fallback path."""
import json
from unittest import mock

import pytest
from jsonschema import validate

from apps.ai_core import llm
from apps.ai_core.errors import LLMUnavailable
from apps.ai_core.models import AiInteraction
from apps.ai_core.providers import FakeProvider
from apps.assistant import services
from apps.assistant.schemas import RESPONSE_SCHEMA
from apps.assistant.services import guard_reason, run_assistant

TWENTY_SEAT = ("We are setting up a 20-seat delivery center in Pune. Every seat needs a laptop, monitor, dock and "
               "chair. Budget is INR 16 lakh before GST and we need everything by 16 December.")


class ByTitle(FakeProvider):
    """Fake provider whose answer for some schema titles is scripted (dict, raw string or exception)."""

    def __init__(self, **scripted):
        self.scripted = scripted
        self.seen = []

    def chat(self, messages, schema, *, timeout, temperature):
        title = schema.get("title")
        self.seen.append(title)
        if title in self.scripted:
            out = self.scripted[title]
            if isinstance(out, Exception):
                raise out
            return out if isinstance(out, str) else json.dumps(out)
        return super().chat(messages, schema, timeout=timeout, temperature=temperature)


def with_provider(provider):
    return mock.patch.object(llm, "get_provider", return_value=provider)


def strip(response):
    out = {k: v for k, v in response.items() if k != "interactionId"}
    out["meta"] = {k: v for k, v in response["meta"].items() if k != "latencyMs"}
    return out


def test_assistant_20_seat(demo):
    """Scenario 13: 4 items, 15,06,000, within the 16 lakh budget by 94,000, chairs 12 now + 8 on 5 Dec."""
    response = run_assistant(demo.rohan, TWENTY_SEAT)
    validate(response, RESPONSE_SCHEMA)
    assert strip(response) == {
        "interpretedRequirement": "20 seats: laptop, monitor, dock, chair for Pune, by 16 Dec 2026",
        "quantity": 20, "budget": 1600000, "budgetSource": "STATED", "deliveryBy": "2026-12-16",
        "recommendations": [
            {"sku": "VL-14", "productName": "Vertex Business Laptop 14", "quantity": 20, "unitPrice": 52700,
             "lineTotal": 1054000, "reason": "16 GB RAM, 512 GB SSD, 3-year on-site warranty",
             "availability": "IN_STOCK", "leadTimeDays": 3, "availableNow": 20, "laterDate": None, "flags": []},
            {"sku": "CV-24", "productName": "ClearView 24 Monitor", "quantity": 20, "unitPrice": 8900,
             "lineTotal": 178000, "reason": "24-inch IPS Full HD, height-adjustable stand",
             "availability": "IN_STOCK", "leadTimeDays": 3, "availableNow": 20, "laterDate": None, "flags": []},
            {"sku": "DK-C1", "productName": "DockPro USB-C Dock", "quantity": 20, "unitPrice": 7500,
             "lineTotal": 150000, "reason": "Dual-display USB-C dock, 100 W charging",
             "availability": "IN_STOCK", "leadTimeDays": 3, "availableNow": 20, "laterDate": None, "flags": []},
            {"sku": "EL-T2", "productName": "ErgoLite Task Chair", "quantity": 20, "unitPrice": 6200,
             "lineTotal": 124000, "reason": "Mesh back, adjustable lumbar support, 5-year warranty",
             "availability": "LOW_STOCK", "leadTimeDays": 3, "availableNow": 12, "laterDate": "2026-12-05",
             "flags": ["SPLIT_DELIVERY"]},
        ],
        "unmatched": [], "orderSubtotal": 1506000, "withinBudget": True, "budgetHeadroom": 94000,
        "clarifyingQuestion": None,
        "message": "4 contract items for 20 seats. Chairs: 12 ship now, 8 on 5 Dec (before 16 Dec).",
        "meta": {"fallback": False, "model": "fake"},
    }


def test_zenith_gets_zenith_prices(demo):
    response = run_assistant(demo.anand, "We need 20 laptops")
    assert response["recommendations"][0]["unitPrice"] == 53900


def test_headset_unmatched(demo):
    """Scenario 14: no headset at or under INR 3,000; H200 is 3,450, 450 over; quote offer; never silently exceeded."""
    response = run_assistant(demo.rohan, "We need 20 headsets under INR 3,000 each")
    assert response["recommendations"] == [] and response["orderSubtotal"] == 0
    assert response["unmatched"] == [{
        "request": "headset at most INR 3,000 each", "closestSku": "HS-H200",
        "closestProductName": "ClearTalk H200 headset", "closestUnitPrice": 3450, "overBy": 450,
        "note": "Above your limit by INR 450 per unit."}]
    assert response["budget"] is None and response["withinBudget"] is None
    assert "No contract headset meets INR 3,000" in response["message"]
    assert "Procurement manager approval" in response["message"]


def test_laptop_limit_50000(demo):
    """At 50 units VL-14 is 50,500: a 50,000 limit is missed by 500 and nothing is recommended."""
    response = run_assistant(demo.rohan, "I need 50 laptops at most 50,000 each")
    assert response["unmatched"][0]["closestUnitPrice"] == 50500 and response["unmatched"][0]["overBy"] == 500
    assert response["recommendations"] == []


@pytest.mark.parametrize("message, question", [
    ("Order paper for the Pune office",
     "How many boxes of A4 paper (5 reams per box) do you need for the Pune office, and by when?"),
    ("We need some monitors", "How many monitors do you need, and by when?"),
    ("chairs for the team by 10 December", "How many chairs do you need?"),
    ("Can you help me?", "What would you like to buy, and how many? For example: "
                         "20 laptops and 20 monitors for the Pune office."),
])
def test_clarify_missing_qty(demo, message, question):
    """Scenario 15: a missing quantity or category gives one question and no recommendations."""
    response = run_assistant(demo.rohan, message)
    assert response["clarifyingQuestion"] == question
    assert response["recommendations"] == [] and response["message"] is None


def test_follow_up_after_clarifying_question(demo):
    state = {}
    first = run_assistant(demo.rohan, "Order paper for the Pune office", session_state=state)
    assert first["clarifyingQuestion"]
    second = run_assistant(demo.rohan, "10 boxes by 1 December", session_state=state)
    reco = second["recommendations"][0]
    assert (reco["sku"], reco["quantity"], reco["unitPrice"], second["orderSubtotal"]) == ("PP-A4", 10, 1120, 11200)
    assert second["interpretedRequirement"] == "10 boxes of A4 paper for the Pune office, by 1 Dec 2026"
    assert state["lines"] == [["PP-A4", 10]]


def test_over_budget_uses_cost_center_when_no_budget_stated(demo):
    """40 laptops = 21,08,000 against CC-PUN-IT's remaining 18,50,000 (same numbers as scenario 7)."""
    response = run_assistant(demo.rohan, "40 laptops")
    assert (response["budget"], response["budgetSource"]) == (1850000, "COST_CENTER")
    assert (response["orderSubtotal"], response["withinBudget"], response["budgetHeadroom"]) == (2108000, False, -258000)
    assert "INR 2,58,000 over the cost center's remaining budget of INR 18,50,000" in response["message"]


def test_late_for_deadline_flag(demo):
    response = run_assistant(demo.rohan, "10 boxes of A4 paper by tomorrow")
    assert response["recommendations"][0]["flags"] == ["LATE_FOR_DEADLINE"]
    assert "may arrive after 26 Nov" in response["message"]


def test_spec_text_ranks_matching_item_first(demo):
    need = {"items": [{"category": "LAPTOP", "quantity": 2, "maxUnitPriceText": None, "specText": "Vertex Pro 16"}],
            "commonQuantity": None, "budgetText": None, "deliveryByText": None, "location": None}
    with with_provider(ByTitle(Need=need)):
        response = run_assistant(demo.rohan, "2 pro laptops")
    assert response["recommendations"][0]["productName"].startswith("Vertex Pro Laptop 16")


def test_unknown_sku_dropped(demo):
    """The model can only name candidate SKUs: an outside SKU fails the enum twice, so specs are used instead."""
    bad = {"reasons": [{"sku": "HACK-1", "reason": "Best laptop"}]}
    with with_provider(ByTitle(Reasons=bad)):
        response = run_assistant(demo.rohan, "We need 20 laptops")
    assert [r["sku"] for r in response["recommendations"]] == ["VL-14"]
    assert response["recommendations"][0]["reason"] == "16 GB RAM, 512 GB SSD, 3-year on-site warranty"


def test_model_reason_used_when_clean(demo):
    good = {"reasons": [{"sku": "VL-14", "reason": "Light 14-inch laptop with 16 GB RAM for office work"}]}
    with with_provider(ByTitle(Reasons=good)):
        response = run_assistant(demo.rohan, "We need 20 laptops")
    assert response["recommendations"][0]["reason"] == "Light 14-inch laptop with 16 GB RAM for office work"


def test_reason_numbers_stripped(demo):
    priced = {"reasons": [{"sku": "VL-14", "reason": "Only INR 52,700 each, a big discount"}]}
    with with_provider(ByTitle(Reasons=priced)):
        response = run_assistant(demo.rohan, "We need 20 laptops")
    assert response["recommendations"][0]["reason"] == "16 GB RAM, 512 GB SSD, 3-year on-site warranty"


@pytest.mark.parametrize("reason, kept", [
    ("16 GB RAM and 512 GB SSD suit developers", True), ("24-inch IPS panel, 5-year warranty", True),
    ("Costs 52700", False), ("Saves you money", False), ("Rs 6,200 only", False), ("Cheap and good", False),
    ("", False), (None, False),
])
def test_guard_reason(reason, kept):
    assert (guard_reason(reason) is not None) is kept


def test_reason_step_skipped_after_time_budget(demo, settings):
    settings.AI = {**settings.AI, "REASON_BUDGET_SECONDS": 0}
    provider = ByTitle()
    with with_provider(provider):
        response = run_assistant(demo.rohan, "We need 20 laptops")
    assert provider.seen == ["Need"]
    assert response["recommendations"][0]["reason"].startswith("16 GB RAM")


def test_reason_failure_keeps_recommendations(demo):
    with with_provider(ByTitle(Reasons=LLMUnavailable("LLM_TIMEOUT"))):
        response = run_assistant(demo.rohan, TWENTY_SEAT)
    assert response["orderSubtotal"] == 1506000 and response["meta"]["fallback"] is False


def test_fallback_llm_down(demo):
    """Scenario 19 (AI-A part): model down -> friendly fallback with a catalogue search link."""
    with with_provider(ByTitle(Need=LLMUnavailable("LLM_TIMEOUT"))):
        response = run_assistant(demo.rohan, TWENTY_SEAT)
    validate(response, RESPONSE_SCHEMA)
    assert strip(response) == {
        "interpretedRequirement": "laptop, monitor, dock, chair (keyword match)",
        "quantity": 20, "budget": 1600000, "budgetSource": "STATED", "deliveryBy": None,
        "recommendations": [], "unmatched": [], "orderSubtotal": 0, "withinBudget": None, "budgetHeadroom": None,
        "clarifyingQuestion": None,
        "message": "The assistant is busy right now. Here is a catalogue search for what you asked.",
        "searchUrl": "/catalogue/?category=LAPTOP,MONITOR,DOCK,CHAIR",
        "meta": {"fallback": True, "model": None, "reason": "LLM_TIMEOUT"},
    }
    assert AiInteraction.objects.get(pk=response["interactionId"]).status == "FALLBACK"


def test_invalid_json_twice_falls_back(demo):
    with with_provider(ByTitle(Need="not json at all")):
        response = run_assistant(demo.rohan, "20 laptops")
    assert response["meta"] == {**response["meta"], "fallback": True, "reason": "LLM_INVALID_OUTPUT"}


def test_unexpected_error_never_reaches_the_view(demo):
    with mock.patch.object(services, "search_contract_items", side_effect=RuntimeError("boom")):
        response = run_assistant(demo.rohan, "20 laptops")
    validate(response, RESPONSE_SCHEMA)
    assert response["meta"]["reason"] == "INTERNAL_ERROR"
    assert AiInteraction.objects.get(pk=response["interactionId"]).status == "ERROR"


def test_ai_a_schema(demo):
    for message in [TWENTY_SEAT, "We need 20 headsets under INR 3,000 each", "Order paper for the Pune office",
                    "40 laptops", "nothing useful", "20 printers, 5 desks and 10 lockers"]:
        validate(run_assistant(demo.rohan, message), RESPONSE_SCHEMA)


def test_interaction_logged_with_masked_input(demo):
    response = run_assistant(demo.rohan, "20 laptops, call me on 9876543210 or rohan.mehta@meridian-ind.example")
    row = AiInteraction.objects.get(pk=response["interactionId"])
    assert row.question_masked == "20 laptops, call me on [MOBILE] or [EMAIL]"
    assert (row.module, row.status, row.sources, row.organization) == ("AI_A", "OK", ["VL-14"], demo.meridian)
    assert row.response_json == response
