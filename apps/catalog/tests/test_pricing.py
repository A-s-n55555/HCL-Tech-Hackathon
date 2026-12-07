"""I-10 contract pricing: tier boundaries, company isolation, contract validity, search filters."""
import datetime as dt
from decimal import Decimal

import pytest

from apps.catalog.models import CatalogItem, ContractPrice, Supplier
from apps.catalog.pricing import NotOnContract, get_tier_price, search_contract_items, tiers_for


@pytest.mark.parametrize("qty, expected", [(1, 54900), (9, 54900), (10, 52700), (49, 52700), (50, 50500), (500, 50500)])
def test_tier_boundaries(demo, qty, expected):
    assert get_tier_price(demo.meridian, demo.item("VL-14"), qty) == Decimal(expected)


def test_contract_isolation(demo):
    """Scenario 4: same item, same quantity, each company gets its own contract price."""
    vl14 = demo.item("VL-14")
    assert get_tier_price(demo.meridian, vl14, 20) == Decimal("52700")
    assert get_tier_price(demo.zenith, vl14, 20) == Decimal("53900")


def test_tiers_for_lists_own_tiers_in_order(demo):
    tiers = tiers_for(demo.meridian, demo.item("VL-14"))
    assert [(t.min_qty, t.max_qty, t.unit_price) for t in tiers] == [
        (1, 9, Decimal("54900")), (10, 49, Decimal("52700")), (50, None, Decimal("50500"))]
    assert tiers[2].as_json() == {"minQty": 50, "maxQty": None, "unitPrice": 50500}


def test_item_without_contract_raises(demo):
    item = CatalogItem.objects.create(sku="ZZ-1", name="No contract", category="OTHER", list_price=10,
                                      supplier=Supplier.objects.first())
    with pytest.raises(NotOnContract):
        get_tier_price(demo.meridian, item, 1)


def test_expired_contract_is_ignored(demo):
    vl14 = demo.item("VL-14")
    ContractPrice.objects.filter(organization=demo.zenith, item=vl14).update(valid_to=dt.date(2026, 11, 24))
    with pytest.raises(NotOnContract):
        get_tier_price(demo.zenith, vl14, 5)
    assert not search_contract_items(demo.zenith, query="VL-14").exists()


@pytest.mark.parametrize("bad", [0, -1, 2.5, "3", True])
def test_bad_quantity_rejected(demo, bad):
    with pytest.raises(ValueError):
        get_tier_price(demo.meridian, demo.item("VL-14"), bad)


def test_search_by_category_orders_cheapest_first(demo):
    skus = list(search_contract_items(demo.meridian, category="HEADSET", qty=20).values_list("sku", flat=True))
    assert skus[0] == "HS-H200"
    assert all(sku.startswith("HS") for sku in skus)


def test_search_max_unit_price_uses_the_tier_for_qty(demo):
    """50 laptops: VL-14 costs 50,500 each, so a 50,000 limit leaves no laptop."""
    assert not search_contract_items(demo.meridian, category="LAPTOP", qty=50, max_unit_price=50000).exists()
    first = search_contract_items(demo.meridian, category="LAPTOP", qty=50, max_unit_price=50500).first()
    assert first.sku == "VL-14" and first.contract_unit_price == Decimal("50500")


def test_search_query_and_category_list(demo):
    found = search_contract_items(demo.meridian, query="clearview 24")
    assert [i.sku for i in found] == ["CV-24"]
    cats = set(search_contract_items(demo.meridian, category="LAPTOP,MONITOR").values_list("category", flat=True))
    assert cats == {"LAPTOP", "MONITOR"}


def test_zenith_sees_only_its_contract_items(demo):
    meridian_count = search_contract_items(demo.meridian).count()
    zenith_count = search_contract_items(demo.zenith).count()
    assert meridian_count == 132
    assert 0 < zenith_count < meridian_count


def test_seed_demo_command_loads_catalogue(db):
    """The real seed_demo command (M1) runs catalog.seed(ctx) after core, twice with --reset."""
    from django.core.management import call_command

    from apps.catalog.models import CatalogItem, ContractPrice

    for _ in range(2):
        call_command("seed_demo", "--reset", "--only", "core", "catalog")
    assert CatalogItem.objects.count() == 132 and CatalogItem.objects.filter(sku="VL-14").exists()
    assert ContractPrice.objects.filter(item__sku="VL-14").count() == 6
