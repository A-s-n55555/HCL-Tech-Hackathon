"""I-12 stock status and split delivery."""
import datetime as dt

from apps.catalog.stock import IN_STOCK, LOW_STOCK, OUT_OF_STOCK, split_delivery, stock_status


def test_stock_status(demo):
    chair = demo.item("EL-T2")
    assert stock_status(chair) == LOW_STOCK  # 12 < 20
    assert stock_status(demo.item("VL-14")) == IN_STOCK
    chair.stock_qty = 0
    assert stock_status(chair) == OUT_OF_STOCK
    chair.stock_qty = 20
    assert stock_status(chair) == IN_STOCK  # the threshold itself is not low


def test_split_delivery(demo):
    """EL-T2: 20 ordered, 12 now, 8 on 2026-12-05 (demo date 2026-11-25 + 10 restock days)."""
    assert split_delivery(demo.item("EL-T2"), 20) == (12, 8, dt.date(2026, 12, 5))
    assert split_delivery(demo.item("EL-T2"), 12) == (12, 0, None)
    assert split_delivery(demo.item("VL-14"), 20) == (20, 0, None)
