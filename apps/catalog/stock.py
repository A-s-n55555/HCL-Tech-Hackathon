"""
I-12 stock (owner M2). Frozen signatures:

    stock_status(item) -> 'IN_STOCK' | 'LOW_STOCK' | 'OUT_OF_STOCK'
    split_delivery(item, qty) -> (qty_now, qty_later, later_date | None)

LOW_STOCK when stock is below LOW_STOCK_THRESHOLD (20). Quantity above stock ships later, after the
item's restock_days counted from today (EL-T2: 20 ordered, 12 now, 8 on 2026-12-05).
"""
import datetime as dt

from django.conf import settings

from apps.core.clock import today

IN_STOCK, LOW_STOCK, OUT_OF_STOCK = "IN_STOCK", "LOW_STOCK", "OUT_OF_STOCK"


def stock_status(item):
    if item.stock_qty <= 0:
        return OUT_OF_STOCK
    if item.stock_qty < settings.PROCUREHUB["LOW_STOCK_THRESHOLD"]:
        return LOW_STOCK
    return IN_STOCK


def split_delivery(item, qty):
    available = max(item.stock_qty, 0)
    if qty <= available:
        return qty, 0, None
    return available, qty - available, today() + dt.timedelta(days=item.restock_days)
