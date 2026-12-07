"""Shared pytest fixtures for M1's apps (import from a tests/conftest.py). Owner: M1.

    from apps.core.testing import *  # noqa: F401,F403
"""
import pytest

from apps.core.management.commands.seed_demo import SeedContext


@pytest.fixture(autouse=True)
def _fast_password_hasher(settings):
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@pytest.fixture(autouse=True)
def _demo_settings(settings):
    settings.PROCUREHUB = {**settings.PROCUREHUB, "DEMO_DATE": "2026-11-25"}
    settings.AI = {**settings.AI, "PROVIDER": "fake"}


@pytest.fixture
def demo(db):
    """Core demo data: two companies, three cost centers, nine users, sequences."""
    from apps.core import seed as core_seed

    ctx = SeedContext()
    core_seed.seed(ctx)
    return ctx


@pytest.fixture
def login_as(client):
    def _login(user):
        client.force_login(user)
        return client

    return _login
