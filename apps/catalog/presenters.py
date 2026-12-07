"""Shapes catalogue items for pages and JSON (one place, so both show the same numbers)."""
from collections import defaultdict

from apps.core.clock import today
from apps.core.money import to_json_amount

from .models import ContractPrice
from .pricing import Tier
from .stock import stock_status


def tiers_by_item(org, items):
    """{item_id: [Tier, ...]} for a page of items in one query."""
    on = today()
    rows = (ContractPrice.objects.filter(organization=org, item__in=items, valid_from__lte=on)
            .exclude(valid_to__lt=on).order_by("item_id", "min_qty"))
    result = defaultdict(list)
    for r in rows:
        result[r.item_id].append(Tier(r.min_qty, r.max_qty, r.unit_price))
    return result


def item_json(item, tiers):
    return {
        "sku": item.sku, "name": item.name, "category": item.category, "keySpecs": item.key_specs,
        "tiers": [t.as_json() for t in tiers],
        "listPrice": to_json_amount(item.list_price), "stockQty": item.stock_qty,
        "availability": stock_status(item), "leadTimeDays": item.lead_time_days,
    }
