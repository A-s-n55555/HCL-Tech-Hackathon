"""
I-11 cart (owner M2). Frozen signatures:

    get_cart_summary(user) -> CartSummary(lines, subtotal, gst, total, list_subtotal, savings)
    clear_cart(user) -> None

Plus the cart operations used by the cart page and JSON API: set_quantity, add_quantity, summary_to_json.
Prices are never stored in the cart: every summary re-prices each line from the contract, so the tier
always matches the current quantity and a client can never send its own price.
"""
from dataclasses import dataclass, field
from decimal import Decimal

from django.db import transaction

from apps.core.errors import DomainError
from apps.core.money import gst_for, money, to_json_amount

from .models import Cart, CartItem, CatalogItem
from .pricing import NotOnContract, get_tier_price
from .stock import split_delivery, stock_status

MAX_QTY = 10000
QTY_MESSAGE = f"Enter a whole number from 1 to {MAX_QTY}."


@dataclass(frozen=True)
class CartLine:
    item: CatalogItem
    quantity: int
    unit_price: Decimal
    line_total: Decimal
    list_unit_price: Decimal
    availability: str
    qty_now: int
    qty_later: int
    later_date: object = None

    @property
    def list_line_total(self):
        return money(self.list_unit_price * self.quantity)


@dataclass(frozen=True)
class CartSummary:
    lines: list = field(default_factory=list)
    subtotal: Decimal = Decimal("0.00")
    gst: Decimal = Decimal("0.00")
    total: Decimal = Decimal("0.00")
    list_subtotal: Decimal = Decimal("0.00")
    savings: Decimal = Decimal("0.00")

    @property
    def item_count(self):
        return sum(line.quantity for line in self.lines)


def _parse_qty(value, *, allow_zero):
    if isinstance(value, bool):
        raise DomainError("VALIDATION_ERROR", "Check the quantity.", {"quantity": QTY_MESSAGE})
    try:
        qty = int(value)
        if str(value).strip() != str(qty) and not isinstance(value, int):
            raise ValueError
    except (TypeError, ValueError):
        raise DomainError("VALIDATION_ERROR", "Check the quantity.", {"quantity": QTY_MESSAGE}) from None
    low = 0 if allow_zero else 1
    if not low <= qty <= MAX_QTY:
        raise DomainError("VALIDATION_ERROR", "Check the quantity.", {"quantity": QTY_MESSAGE})
    return qty


def _contract_item(user, sku):
    item = CatalogItem.objects.filter(sku=sku, is_active=True).first()
    if item is None:
        raise DomainError("NOT_FOUND", "Not found.", status=404)
    try:
        get_tier_price(user.organization, item, 1)
    except NotOnContract:
        # Same answer as a missing SKU: never reveal what other companies can buy.
        raise DomainError("NOT_FOUND", "Not found.", status=404) from None
    return item


def _cart_for(user, create):
    if create:
        cart, _ = Cart.objects.get_or_create(user=user, defaults={"organization": user.organization})
        return cart
    return Cart.objects.filter(user=user).first()


@transaction.atomic
def set_quantity(user, sku, quantity):
    """Set one line to `quantity` (0 removes it). Returns the new CartSummary."""
    qty = _parse_qty(quantity, allow_zero=True)
    item = _contract_item(user, sku)
    cart = _cart_for(user, create=True)
    if qty == 0:
        CartItem.objects.filter(cart=cart, item=item).delete()
    else:
        CartItem.objects.update_or_create(cart=cart, item=item, defaults={"quantity": qty})
    cart.save(update_fields=["updated_at"])
    return get_cart_summary(user)


@transaction.atomic
def add_quantity(user, sku, quantity):
    """Add `quantity` to the line (catalogue 'Add to cart'). Returns the new CartSummary."""
    qty = _parse_qty(quantity, allow_zero=False)
    item = _contract_item(user, sku)
    cart = _cart_for(user, create=True)
    line = CartItem.objects.select_for_update().filter(cart=cart, item=item).first()
    new_qty = qty + (line.quantity if line else 0)
    if new_qty > MAX_QTY:
        raise DomainError("VALIDATION_ERROR", "Check the quantity.", {"quantity": QTY_MESSAGE})
    return set_quantity(user, sku, new_qty)


def get_cart_summary(user):
    cart = _cart_for(user, create=False)
    if cart is None:
        return CartSummary()
    lines = []
    for row in cart.items.select_related("item"):
        item = row.item
        try:
            unit = get_tier_price(user.organization, item, row.quantity)
        except NotOnContract:
            continue  # contract ended since the item was added: the line no longer counts
        now_qty, later_qty, later_date = split_delivery(item, row.quantity)
        lines.append(CartLine(
            item=item, quantity=row.quantity, unit_price=unit, line_total=money(unit * row.quantity),
            list_unit_price=item.list_price, availability=stock_status(item),
            qty_now=now_qty, qty_later=later_qty, later_date=later_date,
        ))
    subtotal = money(sum((line.line_total for line in lines), Decimal("0")))
    gst = gst_for(subtotal)
    list_subtotal = money(sum((line.list_line_total for line in lines), Decimal("0")))
    return CartSummary(lines=lines, subtotal=subtotal, gst=gst, total=money(subtotal + gst),
                       list_subtotal=list_subtotal, savings=money(list_subtotal - subtotal))


def clear_cart(user):
    CartItem.objects.filter(cart__user=user).delete()


def summary_to_json(summary):
    return {
        "lines": [
            {
                "sku": line.item.sku, "name": line.item.name, "quantity": line.quantity,
                "unitPrice": to_json_amount(line.unit_price), "lineTotal": to_json_amount(line.line_total),
                "listUnitPrice": to_json_amount(line.list_unit_price),
                "availability": line.availability, "qtyNow": line.qty_now, "qtyLater": line.qty_later,
                "laterDate": line.later_date.isoformat() if line.later_date else None,
            }
            for line in summary.lines
        ],
        "itemCount": summary.item_count,
        "subtotal": to_json_amount(summary.subtotal),
        "gst": to_json_amount(summary.gst),
        "total": to_json_amount(summary.total),
        "listSubtotal": to_json_amount(summary.list_subtotal),
        "savings": to_json_amount(summary.savings),
    }
