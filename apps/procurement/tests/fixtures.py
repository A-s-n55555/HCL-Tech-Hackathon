"""
Shared pytest fixtures for M3's apps (procurement, orders, invoices).

`m3` loads the demo data through each app's seed(ctx), the same path seed_demo uses: core (M1),
catalog (M2), then procurement, orders and invoices (M3). Tests look objects up by their agreed
identifiers (emails, codes, SKUs, document numbers), never by database ids.
"""
import datetime as dt
from types import SimpleNamespace

import pytest

FOUR = [("VL-14", 20), ("CV-24", 20), ("DK-C1", 20), ("EL-T2", 20)]  # scenario 5/6: 15,06,000


@pytest.fixture(autouse=True)
def m3_test_settings(settings):
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
    settings.AI = {**settings.AI, "PROVIDER": "fake"}
    settings.PROCUREHUB = {**settings.PROCUREHUB, "DEMO_DATE": "2026-11-25", "GST_RATE": "0.18",
                           "PRICE_TOLERANCE_PCT": "1.0", "LOW_STOCK_THRESHOLD": 20}


@pytest.fixture
def m3(db):
    from apps.catalog import seed as catalog_seed
    from apps.core import seed as core_seed
    from apps.core.management.commands.seed_demo import SeedContext
    from apps.core.models import CostCenter, Organization
    from apps.invoices import seed as invoices_seed
    from apps.orders import seed as orders_seed
    from apps.procurement import seed as procurement_seed

    ctx = SeedContext()
    for module in (core_seed, catalog_seed, procurement_seed, orders_seed, invoices_seed):
        module.seed(ctx)
    return SimpleNamespace(
        ctx=ctx,
        user=ctx.user,  # m3.user["rohan"], ["suresh"], ["kavita"], ["neeraj"], ["anand"] ...
        meridian=Organization.objects.get(org_code="MI-00418"),
        zenith=Organization.objects.get(org_code="ZT-00207"),
        cc_pun=CostCenter.objects.get(code="CC-PUN-IT"),
    )


def fill_cart(user, pairs):
    """Put (sku, qty) pairs in the user's cart through M2's cart service (I-11)."""
    from apps.catalog.cart import set_quantity

    for sku, qty in pairs:
        set_quantity(user, sku, qty)


def header(cost_center, required_by=dt.date(2026, 12, 16)):
    """The requisition form fields (PH-C2) as the service expects them."""
    return {"cost_center": cost_center, "delivery_location": "Pune Delivery Center",
            "required_by": required_by, "justification": "New 20-seat delivery center"}


@pytest.fixture
def login_as(client):
    def _login(user):
        client.logout()
        client.force_login(user)
        return client

    return _login
