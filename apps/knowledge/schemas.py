"""AI-B JSON schemas. Owner: M1.

ANSWER_SCHEMA(k)     - what the model may return (citedChunks restricted to the evidence ids shown)
KB_RESPONSE_SCHEMA   - the final /api/ai/knowledge/ask/ response; ask_question() validates every
                       response against it, and M3's tests and scripts/ai_eval.py import it.
"""


def ANSWER_SCHEMA(k: int) -> dict:  # noqa: N802 - name fixed by the design document
    return {
        "title": "Answer",  # FakeProvider handler key (apps/knowledge/fake.py)
        "type": "object",
        "additionalProperties": False,
        "required": ["answer", "citedChunks", "answerFound"],
        "properties": {
            "answer": {"type": "string", "maxLength": 800},
            "citedChunks": {"type": "array", "items": {"enum": list(range(1, k + 1))}},
            "answerFound": {"type": "boolean"},
        },
    }


SOURCE_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["document", "section", "version", "docType", "score"],
    "properties": {
        "document": {"type": "string", "minLength": 1},
        "section": {"type": "string"},
        "version": {"type": "string", "minLength": 1},
        "docType": {"enum": ["POLICY", "CONTRACT", "PROCEDURE", "MANUAL"]},
        "score": {"type": "number", "minimum": -1, "maximum": 1},
    },
}

KB_RESPONSE_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "AI-B knowledge assistant response",
    "type": "object",
    "additionalProperties": False,
    "required": ["interactionId", "answer", "confidence", "sources", "followUpRequired", "meta"],
    "properties": {
        "interactionId": {"type": ["integer", "null"]},
        "answer": {"type": "string", "minLength": 1},
        "confidence": {"enum": ["HIGH", "MEDIUM", "LOW"]},
        "sources": {"type": "array", "items": SOURCE_SCHEMA},
        "followUpRequired": {"type": "boolean"},
        "meta": {
            "type": "object",
            "required": ["fallback", "model", "retrieval", "latencyMs"],
            "properties": {
                "fallback": {"type": "boolean"},
                "model": {"type": ["string", "null"]},
                "retrieval": {"enum": ["vector", "bm25", "none"]},
                "latencyMs": {"type": "integer", "minimum": 0},
                "bestScore": {"type": "number"},
                "reason": {"type": "string"},
            },
        },
    },
    # A HIGH answer must cite at least one source; a follow-up is always offered when nothing is cited.
    "allOf": [
        {"if": {"properties": {"confidence": {"const": "HIGH"}}},
         "then": {"properties": {"sources": {"minItems": 1}, "followUpRequired": {"const": False}}}},
        {"if": {"properties": {"sources": {"maxItems": 0}}},
         "then": {"properties": {"followUpRequired": {"const": True}, "confidence": {"const": "LOW"}}}},
    ],
}
