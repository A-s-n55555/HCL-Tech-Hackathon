"""
Shared pytest fixtures for M2's apps (catalog, ai_core, assistant).

`demo` loads the seed data through each app's seed(ctx), the same path seed_demo uses, and returns the
objects the tests need by their agreed identifiers (org codes, emails, SKUs), not by database ids.
"""
from types import SimpleNamespace

import pytest


@pytest.fixture(autouse=True)
def m2_test_settings(settings):
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
    settings.AI = {**settings.AI, "PROVIDER": "fake"}
    settings.PROCUREHUB = {**settings.PROCUREHUB, "DEMO_DATE": "2026-11-25", "GST_RATE": "0.18",
                           "LOW_STOCK_THRESHOLD": 20}


@pytest.fixture
def demo(db):
    from apps.catalog import seed as catalog_seed
    from apps.catalog.models import CatalogItem
    from apps.core import seed as core_seed
    from apps.core.management.commands.seed_demo import SeedContext
    from apps.core.models import CostCenter, Organization, User

    ctx = SeedContext()
    core_seed.seed(ctx)
    catalog_seed.seed(ctx)
    return SimpleNamespace(
        meridian=Organization.objects.get(org_code="MI-00418"),
        zenith=Organization.objects.get(org_code="ZT-00207"),
        rohan=User.objects.get(email="rohan.mehta@meridian-ind.example"),
        anand=User.objects.get(email="anand.kulkarni@zenith-tex.example"),
        finance=User.objects.get(email="neeraj.bhat@meridian-ind.example"),
        cc_pun=CostCenter.objects.get(code="CC-PUN-IT"),
        item=lambda sku: CatalogItem.objects.get(sku=sku),
    )


@pytest.fixture
def buyer_client(client, demo):
    client.force_login(demo.rohan)
    return client


@pytest.fixture
def zenith_client(client, demo):
    client.force_login(demo.anand)
    return client
