"""
AI-A buying assistant pipeline (owner M2). Frozen signature (I-41):

    run_assistant(user, message, *, cost_center=None, session_state=None) -> dict   (AI-A response)

Never raises to the view. The model does two narrow jobs: turn the sentence into a structured need
(amounts copied as text), and write a short reason per chosen item. Everything with a number in it
(parsing, search, prices, totals, budget, stock, dates) is code, so no price can be invented.

    mask -> extract (LLM, NEED schema) -> parse (code) -> clarify? -> search + price + check (code)
         -> reasons (LLM, SKU enum; skipped after 6 s) -> guard -> validate -> log -> respond
"""
import datetime as dt
import json
import logging
import re
import time
from dataclasses import dataclass
from decimal import Decimal

from django.conf import settings
from django.urls import reverse
from jsonschema import Draft202012Validator

from apps.ai_core.llm import LLMError, chat_json, chat_model_name, log_interaction, mask_pii
from apps.catalog.models import CatalogItem
from apps.catalog.pricing import get_tier_price, search_contract_items
from apps.catalog.stock import OUT_OF_STOCK, split_delivery, stock_status
from apps.core.clock import today
from apps.core.money import format_inr, money, to_json_amount
from apps.procurement.budget import remaining_budget

from .extraction import parse_date, parse_inr, regex_extract
from .prompts import EXTRACT_SYSTEM, REASON_SYSTEM, extract_user, reason_user
from .schemas import RESPONSE_SCHEMA, need_schema, reason_schema

logger = logging.getLogger(__name__)

MAX_MESSAGE_CHARS = 2000
CATEGORIES = [code for code, _label in CatalogItem.Category.choices]
PLURAL = {"LAPTOP": "laptops", "MONITOR": "monitors", "DOCK": "docks", "CHAIR": "chairs", "PAPER": "paper",
          "HEADSET": "headsets", "STORAGE": "storage items", "PRINTER": "printers", "FURNITURE": "furniture items",
          "OTHER": "items"}
SINGULAR = {"LAPTOP": "laptop", "MONITOR": "monitor", "DOCK": "dock", "CHAIR": "chair", "PAPER": "paper",
            "HEADSET": "headset", "STORAGE": "storage item", "PRINTER": "printer", "FURNITURE": "furniture item",
            "OTHER": "item"}
COUNT_UNIT = {"PAPER": "boxes of A4 paper (5 reams per box)"}
DESCRIBE_UNIT = {"PAPER": "boxes of A4 paper"}
QUOTE_OFFER = "You can request a quote; off-contract items need Procurement manager approval."
_PRICE_TALK = re.compile(r"₹|\binr\b|\brs\b|rupee|lakh|crore|price|cost|discount|cheap|afford|sav(e|es|ing)|"
                         r"\d{1,3}(?:,\d{2,3})+|\d{4,}", re.IGNORECASE)
_VALIDATOR = Draft202012Validator(RESPONSE_SCHEMA)


@dataclass
class NeedItem:
    category: str
    quantity: int | None
    limit: Decimal | None
    limit_text: str | None
    spec_text: str | None


def _amount(d):
    return to_json_amount(d) if d is not None else None


def _day(d):
    return f"{d.day} {d:%b}"


# ---------------------------------------------------------------- entry point
def run_assistant(user, message, *, cost_center=None, session_state=None):
    started = time.monotonic()
    state = session_state if session_state is not None else {}
    message = (message or "").strip()[:MAX_MESSAGE_CHARS]
    masked = mask_pii(message)
    try:
        response, status, sources = _pipeline(user, masked, cost_center or user.cost_center, state, started)
    except Exception:  # last line of defence: the page always gets an answer
        logger.exception("AI-A pipeline failed")
        response, status, sources = _fallback_response(masked, "INTERNAL_ERROR"), "ERROR", []
    return _finish(user, masked, response, status, sources, started)


def _finish(user, masked, response, status, sources, started):
    response["meta"]["latencyMs"] = int((time.monotonic() - started) * 1000)
    response["interactionId"] = 0
    problems = sorted(e.message for e in _VALIDATOR.iter_errors(response))
    if problems:  # should never happen: tests cover every branch; never send an invalid shape
        logger.error("AI-A response failed RESPONSE_SCHEMA: %s", problems[:3])
        response, status, sources = _fallback_response(masked, "INVALID_RESPONSE"), "ERROR", []
        response["meta"]["latencyMs"] = int((time.monotonic() - started) * 1000)
        response["interactionId"] = 0
    row = log_interaction(user, "AI_A", masked, response, sources=sources, confidence="",
                          latency_ms=response["meta"]["latencyMs"], status=status,
                          model_name=response["meta"]["model"] or "")
    response["interactionId"] = row.pk
    row.response_json = response
    row.save(update_fields=["response_json"])
    return response


# ---------------------------------------------------------------- pipeline
def _pipeline(user, masked, cost_center, state, started):
    org = user.organization
    previous = state.get("need")
    try:
        need = chat_json(EXTRACT_SYSTEM.format(categories=", ".join(CATEGORIES)),
                         extract_user(masked, json.dumps(previous or {})), need_schema(CATEGORIES))
    except LLMError as exc:
        logger.warning("AI-A extraction unavailable: %s", exc)
        return _fallback_response(masked, exc.reason), "FALLBACK", []
    model = chat_model_name()
    need = _merge_follow_up(previous, need)
    state["need"] = need
    state["lines"] = []

    now = today()
    stated_budget = parse_inr(need.get("budgetText"))
    delivery_by = parse_date(need.get("deliveryByText"), now)
    if delivery_by and delivery_by < now:
        delivery_by = None
    items = _need_items(need)
    common = need.get("commonQuantity")
    seats = bool(re.search(r"\bseats?\b", masked, re.IGNORECASE)) and common
    location = need.get("location")

    base = {
        "interactionId": 0,
        "interpretedRequirement": _describe(items, common, seats, location, delivery_by),
        "quantity": common or (items[0].quantity if len(items) == 1 else None),
        "budget": None, "budgetSource": None,
        "deliveryBy": delivery_by.isoformat() if delivery_by else None,
        "recommendations": [], "unmatched": [], "orderSubtotal": 0,
        "withinBudget": None, "budgetHeadroom": None, "clarifyingQuestion": None, "message": None,
        "meta": {"fallback": False, "model": model, "latencyMs": 0},
    }

    question = _clarifying_question(items, location, delivery_by)
    if question:
        if stated_budget is not None:
            base.update(budget=_amount(stated_budget), budgetSource="STATED")
        base["clarifyingQuestion"] = question
        return base, "OK", []

    if stated_budget is not None:
        budget, source = stated_budget, "STATED"
    elif cost_center is not None:
        budget, source = remaining_budget(cost_center), "COST_CENTER"
    else:
        budget, source = None, None

    recommendations, unmatched, chosen = [], [], []
    for need_item in items:
        result = _choose(org, need_item, delivery_by, now)
        if result["kind"] == "reco":
            recommendations.append(result["line"])
            chosen.append(result["item"])
        else:
            unmatched.append(result["line"])

    _add_reasons(recommendations, chosen, base["interpretedRequirement"], started)

    if not recommendations and source == "COST_CENTER":
        budget, source = None, None  # nothing to compare: do not show an unrelated budget
    subtotal = money(sum((Decimal(str(r["lineTotal"])) for r in recommendations), Decimal("0")))
    within = headroom = None
    if budget is not None and recommendations:
        within = subtotal <= budget
        headroom = money(budget - subtotal)
    base.update(
        budget=_amount(budget), budgetSource=source, recommendations=recommendations, unmatched=unmatched,
        orderSubtotal=_amount(subtotal), withinBudget=within, budgetHeadroom=_amount(headroom),
        message=_summary(recommendations, unmatched, items, common, seats, delivery_by, subtotal, budget, source),
    )
    state["lines"] = [[r["sku"], r["quantity"]] for r in recommendations]
    return base, "OK", [r["sku"] for r in recommendations]


def _merge_follow_up(previous, need):
    """'10 boxes by Friday' after a clarifying question keeps the earlier items and fills in the gaps."""
    if need.get("items") or not previous or not previous.get("items"):
        return need
    merged = {**previous, "items": [dict(i) for i in previous["items"]]}
    for key in ("commonQuantity", "budgetText", "deliveryByText", "location"):
        if need.get(key):
            merged[key] = need[key]
    return merged


def _need_items(need):
    items, seen = [], set()
    for raw in need.get("items") or []:
        if raw["category"] in seen:
            continue
        seen.add(raw["category"])
        quantity = raw.get("quantity") or need.get("commonQuantity")
        items.append(NeedItem(raw["category"], quantity, parse_inr(raw.get("maxUnitPriceText")),
                              raw.get("maxUnitPriceText"), raw.get("specText")))
    return items


def _describe(items, common, seats, location, delivery_by):
    if not items:
        text = "Request not clear yet"
    elif seats:
        text = f"{common} seats: " + ", ".join(SINGULAR[i.category] for i in items)
    else:
        parts = []
        for i in items:
            unit = DESCRIBE_UNIT.get(i.category, PLURAL[i.category])
            part = f"{i.quantity} {unit}" if i.quantity else PLURAL[i.category].capitalize()
            if i.limit is not None:
                part += f", at most INR {format_inr(i.limit)} each"
            parts.append(part)
        text = "; ".join(parts)
    if location:
        text += f" for {location}"
    if delivery_by:
        text += f", by {_day(delivery_by)} {delivery_by.year}"
    return text[0].upper() + text[1:]


def _clarifying_question(items, location, delivery_by):
    if not items:
        return ("What would you like to buy, and how many? For example: "
                "20 laptops and 20 monitors for the Pune office.")
    missing = [i for i in items if not i.quantity]
    if not missing:
        return None
    what = " and ".join(COUNT_UNIT.get(i.category, PLURAL[i.category]) for i in missing)
    where = f" for {location}" if location else ""
    when = "" if delivery_by else ", and by when"
    return f"How many {what} do you need{where}{when}?"


def _spec_score(item, spec_text):
    if not spec_text:
        return 0
    words = set(re.findall(r"[a-z0-9]+", spec_text.lower())) - {"a", "an", "the", "with", "and", "of", "for"}
    haystack = " ".join([item.name, item.key_specs, *map(str, (item.specifications or {}).values())]).lower()
    return sum(1 for w in words if w in haystack)


def _choose(org, need_item, delivery_by, now):
    qty = need_item.quantity
    candidates = list(search_contract_items(org, category=need_item.category, qty=qty))
    # best spec match first, then the lowest contract price at this quantity
    candidates.sort(key=lambda c: (-_spec_score(c, need_item.spec_text), c.contract_unit_price, c.sku))
    request_text = f"{SINGULAR[need_item.category]}" + (
        f" at most INR {format_inr(need_item.limit)} each" if need_item.limit is not None else "")
    within = [c for c in candidates if need_item.limit is None or c.contract_unit_price <= need_item.limit]
    if not within:
        if candidates:
            closest = min(candidates, key=lambda c: (c.contract_unit_price, c.sku))
            over = money(closest.contract_unit_price - need_item.limit)
            line = {"request": request_text, "closestSku": closest.sku, "closestProductName": closest.name,
                    "closestUnitPrice": _amount(closest.contract_unit_price), "overBy": _amount(over),
                    "note": f"Above your limit by INR {format_inr(over)} per unit."}
        else:
            line = {"request": request_text, "closestSku": None, "closestProductName": None,
                    "closestUnitPrice": None, "overBy": None,
                    "note": f"There is no {SINGULAR[need_item.category]} on your company's contract."}
        return {"kind": "unmatched", "line": line, "limit": need_item.limit, "category": need_item.category}

    item = within[0]
    unit = get_tier_price(org, item, qty)  # same function as the cart: one source of prices
    qty_now, qty_later, later_date = split_delivery(item, qty)
    availability = stock_status(item)
    flags = []
    if qty_later:
        flags.append("SPLIT_DELIVERY")
    ready_by = later_date or (now + dt.timedelta(days=item.lead_time_days))
    if delivery_by and ready_by > delivery_by:
        flags.append("LATE_FOR_DEADLINE")
    if availability == OUT_OF_STOCK:
        flags.append("OUT_OF_STOCK")
    line = {
        "sku": item.sku, "productName": item.name, "quantity": qty,
        "unitPrice": _amount(unit), "lineTotal": _amount(money(unit * qty)),
        "reason": "", "availability": availability, "leadTimeDays": item.lead_time_days,
        "availableNow": qty_now, "laterDate": later_date.isoformat() if later_date else None, "flags": flags,
    }
    return {"kind": "reco", "line": line, "item": item}


def spec_reason(item):
    return (item.key_specs or item.name)[:140]


def guard_reason(reason):
    """A model reason is used only if it is short and says nothing about money; otherwise None."""
    if not reason or not reason.strip() or _PRICE_TALK.search(reason):
        return None
    return reason.strip()[:140]


def _add_reasons(recommendations, items, requirement, started):
    model_reasons = {}
    elapsed = time.monotonic() - started
    budget = settings.AI.get("REASON_BUDGET_SECONDS", 6.0)
    if recommendations and elapsed < budget:
        skus = [i.sku for i in items]
        try:
            out = chat_json(REASON_SYSTEM, reason_user(requirement, items), reason_schema(skus),
                            timeout=max(settings.AI["TIMEOUT_SECONDS"] - elapsed, 3))
            model_reasons = {r["sku"]: r["reason"] for r in out["reasons"] if r["sku"] in skus}
        except LLMError as exc:
            logger.info("AI-A reasons fell back to specs: %s", exc)
    for line, item in zip(recommendations, items):
        line["reason"] = guard_reason(model_reasons.get(item.sku)) or spec_reason(item)


def _summary(recommendations, unmatched, items, common, seats, delivery_by, subtotal, budget, source):
    parts = []
    if recommendations:
        count = len(recommendations)
        head = f"{count} contract item{'s' if count != 1 else ''}"
        parts.append(head + (f" for {common} seats." if seats else "."))
        for r in recommendations:
            if "SPLIT_DELIVERY" in r["flags"]:
                later = dt.date.fromisoformat(r["laterDate"])
                label = _label_for(r["sku"])
                note = f"{label}: {r['availableNow']} ship now, {r['quantity'] - r['availableNow']} on {_day(later)}"
                if delivery_by:
                    note += f" ({'before' if later <= delivery_by else 'after'} {_day(delivery_by)})"
                parts.append(note + ".")
            elif "LATE_FOR_DEADLINE" in r["flags"]:
                parts.append(f"{r['productName']} may arrive after {_day(delivery_by)}.")
        if budget is not None and subtotal > budget:
            where = "your budget" if source == "STATED" else "the cost center's remaining budget"
            parts.append(f"The subtotal of INR {format_inr(subtotal)} is INR {format_inr(subtotal - budget)} over "
                         f"{where} of INR {format_inr(budget)}; try a lower quantity or a cheaper contract item.")
    for u in unmatched:
        what = u["request"].split(" at most")[0]
        if u["closestSku"]:
            limit = Decimal(str(u["closestUnitPrice"])) - Decimal(str(u["overBy"]))
            parts.append(f"No contract {what} meets INR {format_inr(limit)}. {u['closestProductName']} is "
                         f"INR {format_inr(u['closestUnitPrice'])} (above the limit). {QUOTE_OFFER}")
        else:
            parts.append(f"There is no {what} on your company's contract. {QUOTE_OFFER}")
    return " ".join(parts) or None


def _label_for(sku):
    item = CatalogItem.objects.filter(sku=sku).only("category").first()
    return PLURAL[item.category].capitalize() if item else sku


# ---------------------------------------------------------------- fallback
def _fallback_response(masked, reason):
    """Model down, too slow or invalid twice: keyword match and a catalogue search link (meta.fallback)."""
    need = regex_extract(masked, CATEGORIES)
    categories = [i["category"] for i in need["items"]]
    quantity = need["commonQuantity"] or (need["items"][0]["quantity"] if len(need["items"]) == 1 else None)
    budget = parse_inr(need["budgetText"])
    url = reverse("catalog:list")
    return {
        "interactionId": 0,
        "interpretedRequirement": (", ".join(SINGULAR[c] for c in categories) + " (keyword match)")
        if categories else "Request not read (keyword match found nothing)",
        "quantity": quantity, "budget": _amount(budget), "budgetSource": "STATED" if budget is not None else None,
        "deliveryBy": None, "recommendations": [], "unmatched": [], "orderSubtotal": 0,
        "withinBudget": None, "budgetHeadroom": None, "clarifyingQuestion": None,
        "message": "The assistant is busy right now. Here is a catalogue search for what you asked.",
        "searchUrl": f"{url}?category={','.join(categories)}" if categories else url,
        "meta": {"fallback": True, "model": None, "latencyMs": 0, "reason": reason},
    }
