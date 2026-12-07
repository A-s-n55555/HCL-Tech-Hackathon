"""
Fake-provider answers for the assistant's schemas (LLM_PROVIDER=fake): the regex extractor stands in
for the model, so tests and laptops without a model run the full pipeline deterministically.
"""
import re

from .extraction import regex_extract


def _first_user_message(messages):
    return next((m["content"] for m in messages if m["role"] == "user"), "")


def fake_need(messages, schema):
    text = _first_user_message(messages)
    match = re.search(r"<message>(.*?)</message>", text, re.DOTALL)
    categories = schema["properties"]["items"]["items"]["properties"]["category"]["enum"]
    return regex_extract(match.group(1) if match else text, categories)


def fake_reasons(messages, schema):
    allowed = schema["properties"]["reasons"]["items"]["properties"]["sku"]["enum"]
    text = _first_user_message(messages)
    reasons = []
    for sku, body in re.findall(r'<item sku="([^"]+)"[^>]*>(.*?)</item>', text, re.DOTALL):
        if sku in allowed:
            reasons.append({"sku": sku, "reason": body.split(";")[0].strip()[:140]})
    return {"reasons": reasons}
