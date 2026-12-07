"""
AI-A schemas (owner M2).

need_schema / reason_schema constrain the model (passed as Ollama's `format` and validated by chat_json).
RESPONSE_SCHEMA describes the JSON the browser receives; the pipeline validates every response against it
and M3's tests and scripts/ai_eval.py import it, so the document, the code and the evidence agree.
"""
AVAILABILITY = ["IN_STOCK", "LOW_STOCK", "OUT_OF_STOCK"]
FLAGS = ["SPLIT_DELIVERY", "LATE_FOR_DEADLINE", "OUT_OF_STOCK"]


def need_schema(categories):
    return {
        "title": "Need", "type": "object", "additionalProperties": False,
        "required": ["items", "commonQuantity", "budgetText", "deliveryByText", "location"],
        "properties": {
            "items": {"type": "array", "maxItems": 8, "items": {
                "type": "object", "additionalProperties": False,
                "required": ["category", "quantity", "maxUnitPriceText", "specText"],
                "properties": {
                    "category": {"enum": list(categories)},
                    "quantity": {"type": ["integer", "null"], "minimum": 1},
                    "maxUnitPriceText": {"type": ["string", "null"]},
                    "specText": {"type": ["string", "null"]},
                }}},
            "commonQuantity": {"type": ["integer", "null"], "minimum": 1},
            "budgetText": {"type": ["string", "null"]},
            "deliveryByText": {"type": ["string", "null"]},
            "location": {"type": ["string", "null"]},
        },
    }


def reason_schema(skus):
    return {
        "title": "Reasons", "type": "object", "additionalProperties": False, "required": ["reasons"],
        "properties": {"reasons": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["sku", "reason"],
            "properties": {"sku": {"enum": list(skus)}, "reason": {"type": "string", "maxLength": 140}},
        }}},
    }


_AMOUNT = {"type": "number"}
_DATE = {"type": ["string", "null"], "pattern": r"^\d{4}-\d{2}-\d{2}$"}

RECOMMENDATION_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["sku", "productName", "quantity", "unitPrice", "lineTotal", "reason", "availability",
                 "leadTimeDays", "availableNow", "laterDate", "flags"],
    "properties": {
        "sku": {"type": "string"}, "productName": {"type": "string"},
        "quantity": {"type": "integer", "minimum": 1},
        "unitPrice": {"type": "number", "exclusiveMinimum": 0}, "lineTotal": _AMOUNT,
        "reason": {"type": "string", "minLength": 1, "maxLength": 200},
        "availability": {"enum": AVAILABILITY},
        "leadTimeDays": {"type": "integer", "minimum": 0},
        "availableNow": {"type": "integer", "minimum": 0},
        "laterDate": _DATE,
        "flags": {"type": "array", "items": {"enum": FLAGS}, "uniqueItems": True},
    },
}

UNMATCHED_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["request", "closestSku", "closestProductName", "closestUnitPrice", "overBy", "note"],
    "properties": {
        "request": {"type": "string"},
        "closestSku": {"type": ["string", "null"]},
        "closestProductName": {"type": ["string", "null"]},
        "closestUnitPrice": {"type": ["number", "null"]},
        "overBy": {"type": ["number", "null"]},
        "note": {"type": "string"},
    },
}

RESPONSE_SCHEMA = {
    "title": "AssistantResponse", "type": "object", "additionalProperties": False,
    "required": ["interactionId", "interpretedRequirement", "quantity", "budget", "budgetSource", "deliveryBy",
                 "recommendations", "unmatched", "orderSubtotal", "withinBudget", "budgetHeadroom",
                 "clarifyingQuestion", "message", "meta"],
    "properties": {
        "interactionId": {"type": "integer"},
        "interpretedRequirement": {"type": "string"},
        "quantity": {"type": ["integer", "null"], "minimum": 1},
        "budget": {"type": ["number", "null"]},
        "budgetSource": {"enum": ["STATED", "COST_CENTER", None]},
        "deliveryBy": _DATE,
        "recommendations": {"type": "array", "items": RECOMMENDATION_SCHEMA},
        "unmatched": {"type": "array", "items": UNMATCHED_SCHEMA},
        "orderSubtotal": _AMOUNT,
        "withinBudget": {"type": ["boolean", "null"]},
        "budgetHeadroom": {"type": ["number", "null"]},
        "clarifyingQuestion": {"type": ["string", "null"]},
        "message": {"type": ["string", "null"]},
        "searchUrl": {"type": "string"},
        "meta": {
            "type": "object", "additionalProperties": False, "required": ["fallback", "model", "latencyMs"],
            "properties": {"fallback": {"type": "boolean"}, "model": {"type": ["string", "null"]},
                           "latencyMs": {"type": "integer", "minimum": 0}, "reason": {"type": "string"}},
        },
    },
}
