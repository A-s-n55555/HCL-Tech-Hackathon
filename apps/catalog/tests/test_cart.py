"""I-11 cart: totals from the brief, re-pricing on quantity change, validation, isolation."""
from decimal import Decimal

import pytest

from apps.catalog.cart import add_quantity, clear_cart, get_cart_summary, set_quantity, summary_to_json
from apps.core.errors import DomainError

FOUR = ["VL-14", "CV-24", "DK-C1", "EL-T2"]


def test_cart_totals(demo):
    """Scenario 5: 20 of each of the four items = 15,06,000 + GST 2,71,080 = 17,77,080; savings 2,78,000."""
    for sku in FOUR:
        set_quantity(demo.rohan, sku, 20)
    s = get_cart_summary(demo.rohan)
    assert (s.subtotal, s.gst, s.total) == (Decimal("1506000"), Decimal("271080"), Decimal("1777080"))
    assert (s.list_subtotal, s.savings) == (Decimal("1784000"), Decimal("278000"))
    assert s.item_count == 80
    chair = next(line for line in s.lines if line.item.sku == "EL-T2")
    assert (chair.availability, chair.qty_now, chair.qty_later, str(chair.later_date)) == ("LOW_STOCK", 12, 8, "2026-12-05")


def test_quantity_change_moves_tier(demo):
    """Scenario 5, second half: 50 laptops are re-priced at 50,500."""
    set_quantity(demo.rohan, "VL-14", 20)
    s = set_quantity(demo.rohan, "VL-14", 50)
    assert s.lines[0].unit_price == Decimal("50500") and s.subtotal == Decimal("2525000")


def test_add_quantity_accumulates_and_zero_removes(demo):
    add_quantity(demo.rohan, "CV-24", 4)
    s = add_quantity(demo.rohan, "CV-24", 6)
    assert s.lines[0].quantity == 10 and s.lines[0].unit_price == Decimal("8900")
    assert set_quantity(demo.rohan, "CV-24", 0).lines == []


@pytest.mark.parametrize("bad", [-1, 10001, "abc", "2.5", None, True])
def test_invalid_quantity(demo, bad):
    with pytest.raises(DomainError) as exc:
        set_quantity(demo.rohan, "VL-14", bad)
    assert exc.value.code == "VALIDATION_ERROR" and "quantity" in exc.value.fields


def test_add_zero_is_invalid(demo):
    with pytest.raises(DomainError):
        add_quantity(demo.rohan, "VL-14", 0)


def test_unknown_or_other_company_sku_is_not_found(demo):
    with pytest.raises(DomainError) as exc:
        set_quantity(demo.rohan, "NOPE-1", 1)
    assert exc.value.status == 404
    # an item only Meridian has a contract for (every third generated item) is a 404 for Zenith
    from apps.catalog.pricing import search_contract_items
    meridian_only = set(search_contract_items(demo.meridian).values_list("sku", flat=True)) - set(
        search_contract_items(demo.zenith).values_list("sku", flat=True))
    with pytest.raises(DomainError) as exc:
        set_quantity(demo.anand, sorted(meridian_only)[0], 1)
    assert exc.value.status == 404


def test_carts_are_per_user(demo):
    set_quantity(demo.rohan, "VL-14", 20)
    assert get_cart_summary(demo.anand).lines == []
    set_quantity(demo.anand, "VL-14", 20)
    assert get_cart_summary(demo.anand).subtotal == Decimal("1078000")  # 20 x 53,900


def test_clear_cart_and_empty_summary(demo):
    assert get_cart_summary(demo.rohan).subtotal == Decimal("0.00")
    set_quantity(demo.rohan, "VL-14", 2)
    clear_cart(demo.rohan)
    assert get_cart_summary(demo.rohan).lines == []


def test_summary_json_shape(demo):
    for sku in FOUR:
        set_quantity(demo.rohan, sku, 20)
    data = summary_to_json(get_cart_summary(demo.rohan))
    assert data["subtotal"] == 1506000 and data["gst"] == 271080 and data["total"] == 1777080
    assert data["savings"] == 278000 and data["itemCount"] == 80
    chair = next(line for line in data["lines"] if line["sku"] == "EL-T2")
    assert chair == {"sku": "EL-T2", "name": "ErgoLite Task Chair", "quantity": 20, "unitPrice": 6200,
                     "lineTotal": 124000, "listUnitPrice": 7400, "availability": "LOW_STOCK",
                     "qtyNow": 12, "qtyLater": 8, "laterDate": "2026-12-05"}
