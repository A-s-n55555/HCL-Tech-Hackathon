"""
AI-A parsing in code (owner M2).

The model only copies amounts, limits and dates as text ('16 lakh', 'under 3,000', '16 December');
these functions turn that text into numbers and dates, so no number ever comes from the model.
regex_extract() is the keyword extractor used when the model is unavailable and by the fake provider.
"""
import datetime as dt
import re
from decimal import Decimal, InvalidOperation

_AMOUNT = r"(?:₹|inr|rs\.?)?\s*\d[\d,]*(?:\.\d+)?\s*(?:lakhs?|lacs?|crores?|cr|k|thousand)?"
_AMOUNT_RE = re.compile(r"(?:₹|\binr\b|\brs\b\.?)?\s*(\d[\d,]*(?:\.\d+)?)\s*(lakhs?|lacs?|crores?|cr\b|k\b|thousand)?",
                        re.IGNORECASE)
_MULTIPLIER = {"lakh": 100000, "lakhs": 100000, "lac": 100000, "lacs": 100000, "crore": 10000000,
               "crores": 10000000, "cr": 10000000, "k": 1000, "thousand": 1000}


def parse_inr(text):
    """'16 lakh' -> 1600000, '1.5 crore' -> 15000000, 'under 3,000' -> 3000, 'INR 50,000' -> 50000."""
    if not text:
        return None
    match = _AMOUNT_RE.search(str(text))
    if not match:
        return None
    try:
        value = Decimal(match.group(1).replace(",", ""))
    except InvalidOperation:
        return None
    unit = (match.group(2) or "").lower()
    value *= _MULTIPLIER.get(unit, 1)
    return value.quantize(Decimal("0.01")) if value > 0 else None


_MONTHS = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
     "november", "december"], start=1)}
_MONTHS.update({name[:3]: num for name, num in list(_MONTHS.items())})
_WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
_MONTH = r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
_DAY_MONTH = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?{_MONTH}\b,?\s*(\d{{4}})?", re.IGNORECASE)
_MONTH_DAY = re.compile(rf"\b{_MONTH}\s+(\d{{1,2}})(?:st|nd|rd|th)?\b,?\s*(\d{{4}})?", re.IGNORECASE)
_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_DMY = re.compile(r"\b(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})\b")


def _make(year, month, day):
    try:
        return dt.date(year, month, day)
    except ValueError:
        return None


def parse_date(text, today):
    """'16 December' -> 2026-12-16 (relative to the demo date); a past day without a year means next year."""
    if not text:
        return None
    text = str(text)
    lowered = text.lower()
    if "tomorrow" in lowered:
        return today + dt.timedelta(days=1)
    if re.search(r"\btoday\b", lowered):
        return today
    for index, name in enumerate(_WEEKDAYS):
        if re.search(rf"\b{name}\b", lowered):  # 'by Friday' = the next Friday after today
            return today + dt.timedelta(days=(index - today.weekday() - 1) % 7 + 1)
    if m := _ISO.search(text):
        return _make(int(m[1]), int(m[2]), int(m[3]))
    if m := _DMY.search(text):
        return _make(int(m[3]), int(m[2]), int(m[1]))
    day = month = year = None
    if m := _DAY_MONTH.search(text):
        day, month, year = int(m[1]), _MONTHS[m[2].lower()[:3]], m[3]
    elif m := _MONTH_DAY.search(text):
        month, day, year = _MONTHS[m[1].lower()[:3]], int(m[2]), m[3]
    if day is None:
        return None
    if year:
        return _make(int(year), month, day)
    candidate = _make(today.year, month, day)
    if candidate and candidate < today:
        candidate = _make(today.year + 1, month, day)
    return candidate


# ---------------------------------------------------------------- keyword extractor
CATEGORY_WORDS = {
    "LAPTOP": ["laptops", "laptop", "notebooks", "notebook"],
    "MONITOR": ["monitors", "monitor", "screens", "screen", "displays", "display"],
    "DOCK": ["docking stations", "docking station", "docks", "dock"],
    "CHAIR": ["chairs", "chair"],
    "PAPER": ["copier paper", "a4 paper", "paper", "reams", "ream"],
    "HEADSET": ["headsets", "headset", "headphones", "headphone"],
    "STORAGE": ["filing cabinets", "filing cabinet", "cabinets", "cabinet", "lockers", "locker", "ssds", "ssd"],
    "PRINTER": ["printers", "printer"],
    "FURNITURE": ["desks", "desk", "tables", "table"],
}
_WORD_NUMBERS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
                 "nine": 9, "ten": 10, "twelve": 12, "fifteen": 15, "twenty": 20, "thirty": 30, "fifty": 50,
                 "hundred": 100}
_NUM = r"(\d{1,5}|" + "|".join(_WORD_NUMBERS) + r")"
_COMMON_QTY = re.compile(
    _NUM + r"[\s-]*(?:seats?|people|persons|employees|staff|users|members|joiners|new hires|boxes|units|pieces|pcs|nos|sets)\b",
    re.IGNORECASE)
_BUDGET = re.compile(r"\bbudget\b(?:\s+(?:is|of|was|:|=|around|about|approx\.?|approximately|total|up\s?to|under|below|within|"
                     r"max(?:imum)?|(?:not|no)\s+more\s+than|less\s+than))*\s*[:=]?\s*(" + _AMOUNT + r")",
                     re.IGNORECASE)
_LIMIT = re.compile(
    r"\b(?:under|below|less than|at most|not more than|no more than|max(?:imum)?(?: of)?|up ?to|within|cheaper than)\s+(" + _AMOUNT + r")"
    r"(\s*(?:each|per unit|per piece|apiece|a piece|/unit|per item))?", re.IGNORECASE)
_DELIVERY = re.compile(r"\b(?:by|before|no later than)\s+((?:\d{1,2}(?:st|nd|rd|th)?\s+(?:of\s+)?[a-z]{3,9}(?:,?\s+\d{4})?)|"
                       r"(?:[a-z]{3,9}\s+\d{1,2}(?:st|nd|rd|th)?(?:,?\s+\d{4})?)|\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{4}|tomorrow|(?:next\s+)?(?:mon|tues|wednes|thurs|fri|satur|sun)day)",
                       re.IGNORECASE)
_LOCATION = re.compile(r"\b(?:in|for|at|to)\s+((?:the\s+|our\s+)?[A-Z][a-z]+(?:\s+(?:office|center|centre|delivery center|branch|campus|plant|warehouse))?)\b")
_NOT_PLACES = {"January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
               "November", "December", "INR", "Rs", "Every", "Each", "The", "Our", "A", "An", "GST"}


def _to_int(word):
    word = word.lower()
    return _WORD_NUMBERS.get(word) if word in _WORD_NUMBERS else int(word)


def _find_categories(text, allowed):
    """[(position, end, category)] for the first mention of each category, in reading order."""
    found = {}
    lowered = text.lower()
    for category, words in CATEGORY_WORDS.items():
        if category not in allowed:
            continue
        for word in words:
            m = re.search(rf"\b{re.escape(word)}\b", lowered)
            if m and (category not in found or m.start() < found[category][0]):
                found[category] = (m.start(), m.end())
    return sorted((start, end, cat) for cat, (start, end) in found.items())


def regex_extract(message, categories=None):
    """Keyword extraction with the same output shape as NEED_SCHEMA (amounts and dates stay text)."""
    text = message or ""
    allowed = set(categories or CATEGORY_WORDS)
    budget = _BUDGET.search(text)
    budget_span = budget.span() if budget else (-1, -1)
    mentions = _find_categories(text, allowed)
    items = []
    for start, _end, category in mentions:
        qty = None
        before = text[max(0, start - 40):start]
        if m := re.search(_NUM + r"\s+(?:[a-zA-Z-]+\s+){0,2}$", before, re.IGNORECASE):
            if not re.search(r"(lakh|crore|inr|rs|₹)\s*$", text[:start - len(before) + m.start(1)], re.IGNORECASE):
                qty = _to_int(m.group(1))
        items.append({"category": category, "quantity": qty, "maxUnitPriceText": None, "specText": None, "_pos": start})
    for limit in _LIMIT.finditer(text):
        if budget_span[0] <= limit.start() < budget_span[1] or not items:
            continue
        if re.search(r"\b(?:total|budget|overall|altogether)\b", text[limit.end():limit.end() + 15], re.IGNORECASE):
            continue
        before = [i for i in items if i["_pos"] < limit.start()]
        target = before[-1] if before else items[0]
        target["maxUnitPriceText"] = limit.group(0).strip()
    common = None
    if m := _COMMON_QTY.search(text):
        common = _to_int(m.group(1))
    location = None
    for m in _LOCATION.finditer(text):
        words = m.group(1).split()
        if words[-1] not in _NOT_PLACES and words[0] not in _NOT_PLACES - {"The", "Our"}:
            location = m.group(1)
            break
    delivery = _DELIVERY.search(text)
    for item in items:
        del item["_pos"]
    return {
        "items": items[:8],
        "commonQuantity": common,
        "budgetText": budget.group(1).strip() if budget else None,
        "deliveryByText": delivery.group(1) if delivery else None,
        "location": location,
    }
