"""
I-10 contract pricing (owner M2). Frozen signatures:

    get_tier_price(org, item, qty) -> Decimal                     raises NotOnContract
    tiers_for(org, item) -> list[Tier]
    search_contract_items(org, *, query=None, category=None, max_unit_price=None, qty=1) -> QuerySet[CatalogItem]

Every price comes from the caller's own company's ContractPrice rows that are valid today
(core.clock.today, so the demo date applies). Items without such a row do not exist for that company.
"""
from dataclasses import dataclass
from decimal import Decimal

from django.db.models import OuterRef, Q, Subquery

from apps.core.clock import today

from .models import CatalogItem, ContractPrice


class NotOnContract(Exception):
    """The item has no valid contract price for this company (and quantity)."""


@dataclass(frozen=True)
class Tier:
    min_qty: int
    max_qty: int | None
    unit_price: Decimal

    def as_json(self):
        from apps.core.money import to_json_amount

        return {"minQty": self.min_qty, "maxQty": self.max_qty, "unitPrice": to_json_amount(self.unit_price)}


def _valid_prices(org, on=None):
    on = on or today()
    return ContractPrice.objects.filter(organization=org, valid_from__lte=on).filter(
        Q(valid_to__isnull=True) | Q(valid_to__gte=on)
    )


def _covers(qty):
    return Q(min_qty__lte=qty) & (Q(max_qty__isnull=True) | Q(max_qty__gte=qty))


def _check_qty(qty):
    if isinstance(qty, bool) or not isinstance(qty, int) or qty < 1:
        raise ValueError("qty must be a whole number of at least 1")


def tiers_for(org, item):
    rows = _valid_prices(org).filter(item=item).order_by("min_qty")
    return [Tier(r.min_qty, r.max_qty, r.unit_price) for r in rows]


def get_tier_price(org, item, qty):
    _check_qty(qty)
    row = (
        _valid_prices(org).filter(item=item).filter(_covers(qty))
        .order_by("-min_qty", "-valid_from").first()
    )
    if row is None:
        raise NotOnContract(f"{item.sku} is not on the contract of organization {org.pk} for quantity {qty}")
    return row.unit_price


def search_contract_items(org, *, query=None, category=None, max_unit_price=None, qty=1):
    """
    Active items that have a contract price for `org` at `qty`, annotated with `contract_unit_price`.

    category: one code, a comma-separated string or a list of codes.
    query: every word must appear in the SKU, name or key specs.
    max_unit_price: keep only items whose contract price at `qty` is at or below it.
    """
    _check_qty(qty)
    price_at_qty = (
        _valid_prices(org).filter(item=OuterRef("pk")).filter(_covers(qty))
        .order_by("-min_qty", "-valid_from").values("unit_price")[:1]
    )
    qs = (
        CatalogItem.objects.filter(is_active=True)
        .annotate(contract_unit_price=Subquery(price_at_qty))
        .filter(contract_unit_price__isnull=False)
    )
    if category:
        codes = category.split(",") if isinstance(category, str) else list(category)
        codes = [c.strip().upper() for c in codes if c and c.strip()]
        if codes:
            qs = qs.filter(category__in=codes)
    if query:
        for word in query.split():
            qs = qs.filter(Q(sku__icontains=word) | Q(name__icontains=word) | Q(key_specs__icontains=word))
    if max_unit_price is not None:
        qs = qs.filter(contract_unit_price__lte=Decimal(str(max_unit_price)))
    return qs.order_by("category", "contract_unit_price", "sku")
