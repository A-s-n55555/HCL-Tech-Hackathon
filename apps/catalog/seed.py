"""
Catalogue demo data (owner M2), synthetic. Run by seed_demo after core.seed (needs MI-00418 and ZT-00207).

Six named SKUs carry the brief's numbers (section 2.12); 126 generated items fill the catalogue.
Generated items in the named categories are premium variants priced above the named SKUs, so the
brief's scenarios (cheapest contract item that meets the need) stay exact.
"""
import datetime as dt
import random
from decimal import Decimal

from apps.core.models import Organization

from .models import CatalogItem, ContractPrice, Supplier

VALID_FROM = dt.date(2026, 4, 1)
VALID_TO = dt.date(2027, 3, 31)

# sku, name, category, key_specs, specifications, list, stock, Meridian tiers [(min, max, price)], Zenith tiers
NAMED = [
    ("VL-14", "Vertex Business Laptop 14", "LAPTOP", "16 GB RAM, 512 GB SSD, 3-year on-site warranty",
     {"RAM": "16 GB", "Storage": "512 GB SSD", "Display": "14-inch FHD", "Warranty": "3-year on-site"},
     62000, 120, [(1, 9, 54900), (10, 49, 52700), (50, None, 50500)],
     [(1, 9, 55900), (10, 49, 53900), (50, None, 51900)]),
    ("CV-24", "ClearView 24 Monitor", "MONITOR", "24-inch IPS Full HD, height-adjustable stand",
     {"Size": "24-inch", "Panel": "IPS", "Resolution": "1920 x 1080"},
     10900, 85, [(1, 9, 9400), (10, 49, 8900), (50, None, 8500)],
     [(1, 9, 9600), (10, 49, 9100), (50, None, 8700)]),
    ("DK-C1", "DockPro USB-C Dock", "DOCK", "Dual-display USB-C dock, 100 W charging",
     {"Ports": "2x HDMI, 3x USB-A, Ethernet", "Power delivery": "100 W"},
     8900, 40, [(1, 9, 7900), (10, 49, 7500), (50, None, 7200)],
     [(1, 9, 8100), (10, 49, 7700), (50, None, 7400)]),
    ("EL-T2", "ErgoLite Task Chair", "CHAIR", "Mesh back, adjustable lumbar support, 5-year warranty",
     {"Back": "Mesh", "Lumbar": "Adjustable", "Warranty": "5-year"},
     7400, 12, [(1, 9, 6600), (10, 49, 6200), (50, None, 5900)],
     [(1, 9, 6800), (10, 49, 6400), (50, None, 6100)]),
    ("PP-A4", "PrimePrint A4 Copier Paper (box of 5 reams)", "PAPER", "75 gsm, 500 sheets per ream, 5 reams per box",
     {"Weight": "75 gsm", "Sheets": "2,500 per box"},
     1190, 860, [(1, 49, 1120), (50, None, 1050)],
     [(1, 49, 1150), (50, None, 1080)]),
    ("HS-H200", "ClearTalk H200 headset", "HEADSET", "USB headset, noise-cancelling microphone",
     {"Connection": "USB-A", "Microphone": "Noise-cancelling"},
     3900, 60, [(1, None, 3450)], [(1, None, 3550)]),
]

# Generated families: (prefix, category, names, base list price range, floor above the named SKU)
FAMILIES = [
    ("VP", "LAPTOP", ["Vertex Pro Laptop 14", "Vertex Pro Laptop 16", "Vertex Ultra Laptop 13"], (72000, 98000)),
    ("CVP", "MONITOR", ["ClearView 27 QHD Monitor", "ClearView 32 4K Monitor"], (16000, 34000)),
    ("DKT", "DOCK", ["DockPro Thunderbolt Dock", "DockPro Travel Hub"], (11000, 19000)),
    ("ELX", "CHAIR", ["ErgoLite Executive Chair", "ErgoLite Pro Chair"], (11000, 24000)),
    ("PPX", "PAPER", ["PrimePrint A3 Paper (box)", "PrimePrint Recycled A4 (box)"], (1500, 2600)),
    ("HSX", "HEADSET", ["ClearTalk H400 Wireless Headset", "ClearTalk H600 ANC Headset"], (5200, 11000)),
    ("ST", "STORAGE", ["SecureStore Filing Cabinet", "SecureStore 1 TB Portable SSD", "SecureStore Locker Unit"], (4500, 26000)),
    ("PR", "PRINTER", ["InkJetPro Office Printer", "LaserPro Mono Printer", "LaserPro Colour MFP"], (12000, 68000)),
    ("FN", "FURNITURE", ["WorkDesk 1400 Desk", "Meeting Table 6-seat", "Pedestal 3-drawer"], (6000, 42000)),
    ("OT", "OTHER", ["Wireless Keyboard and Mouse", "Webcam 1080p", "Laptop Backpack", "Whiteboard 4x3"], (1200, 6500)),
]
GENERATED_COUNT = 126


def _tiers(org, item, rows):
    return [ContractPrice(organization=org, item=item, min_qty=lo, max_qty=hi, unit_price=Decimal(price),
                          valid_from=VALID_FROM, valid_to=VALID_TO) for lo, hi, price in rows]


def seed(ctx):
    meridian = Organization.objects.get(org_code="MI-00418")
    zenith = Organization.objects.get(org_code="ZT-00207")
    supplier = Supplier.objects.create(code="SUP-APEX", name="Apex Office and IT Supplies (synthetic)",
                                       gstin="36AAACA1111B1Z5", email="sales@apex-supplies.example")
    prices = []
    items = {}
    for sku, name, cat, specs_text, specs, list_price, stock, mer, zen in NAMED:
        item = CatalogItem.objects.create(
            sku=sku, name=name, category=cat, key_specs=specs_text, specifications=specs,
            list_price=Decimal(list_price), stock_qty=stock, supplier=supplier)
        items[sku] = item
        prices += _tiers(meridian, item, mer) + _tiers(zenith, item, zen)

    rng = random.Random(20261125)  # fixed seed: same catalogue on every reset
    for n in range(GENERATED_COUNT):
        prefix, cat, names, (low, high) = FAMILIES[n % len(FAMILIES)]
        base = names[(n // len(FAMILIES)) % len(names)]
        sku = f"{prefix}-{100 + n:03d}"
        list_price = Decimal(rng.randrange(low, high, 100))
        item = CatalogItem.objects.create(
            sku=sku, name=f"{base} {chr(65 + n % 26)}{n // 26 + 1}", category=cat,
            key_specs=f"{CatalogItem.Category(cat).label}, model {sku}", specifications={"Model": sku},
            list_price=list_price, stock_qty=rng.choice([0, 8, 25, 40, 75, 150]),
            lead_time_days=rng.choice([2, 3, 5]), restock_days=rng.choice([7, 10, 14]), supplier=supplier)
        items[sku] = item
        p1 = (list_price * Decimal("0.90")).quantize(Decimal("1"))
        p10 = (list_price * Decimal("0.86")).quantize(Decimal("1"))
        p50 = (list_price * Decimal("0.82")).quantize(Decimal("1"))
        prices += _tiers(meridian, item, [(1, 9, p1), (10, 49, p10), (50, None, p50)])
        if n % 3:  # Zenith's contract covers two thirds of the generated items
            prices += _tiers(zenith, item, [(1, 9, p1 + 200), (10, 49, p10 + 200), (50, None, p50 + 200)])
    ContractPrice.objects.bulk_create(prices)
    ctx.items.update(items)
    ctx.log(f"catalog: {len(items)} items, {len(prices)} contract prices")
