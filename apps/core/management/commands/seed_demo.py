"""
seed_demo: load the synthetic demo data in one step. Owner: M1.

    python manage.py seed_demo --reset

Calls every app's seed(ctx) in dependency order: core, catalog, procurement, orders, invoices,
knowledge. An app without a seed.py (not built yet) is skipped. --reset wipes all data first
(flush), so the demo always starts from the same state (risk R13).
"""
import importlib
import time

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

SEED_ORDER = ["core", "catalog", "procurement", "orders", "invoices", "knowledge"]


class SeedContext:
    """Objects created by earlier seeds, by key: ctx.org['MI-00418'], ctx.user['rohan']."""

    def __init__(self, stdout=None):
        self.org = {}
        self.user = {}
        self.cost_center = {}
        self.items = {}
        self.extra = {}
        self._stdout = stdout

    def log(self, message):
        if self._stdout is not None:
            self._stdout.write(f"  {message}")

    def __getattr__(self, name):  # ctx.anything -> a dict other apps can fill
        if name.startswith("_"):
            raise AttributeError(name)
        return self.extra.setdefault(name, {})


def load_seed_module(app):
    module_name = f"apps.{app}.seed"
    try:
        return importlib.import_module(module_name)
    except ModuleNotFoundError as exc:
        if exc.name == module_name:
            return None
        raise  # a real import error inside the seed module must be visible


class Command(BaseCommand):
    help = "Load the synthetic ProcureHub demo data (use --reset to wipe existing data first)."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Delete all data before seeding.")
        parser.add_argument("--only", nargs="*", choices=SEED_ORDER, help="Seed only these apps (for debugging).")

    def handle(self, *args, **options):
        from apps.core.models import Organization

        started = time.monotonic()
        if options["reset"]:
            self.stdout.write("Resetting the database (flush)...")
            call_command("flush", interactive=False, verbosity=0)
        elif Organization.objects.exists():
            raise CommandError("Data already present. Run with --reset to wipe and reseed.")

        ctx = SeedContext(self.stdout)
        apps = options.get("only") or SEED_ORDER
        for app in apps:
            module = load_seed_module(app)
            if module is None or not hasattr(module, "seed"):
                self.stdout.write(self.style.WARNING(f"- {app}: no seed.py yet, skipped"))
                continue
            self.stdout.write(f"- {app}")
            with transaction.atomic():
                module.seed(ctx)
        self.stdout.write(self.style.SUCCESS(f"Demo data ready in {time.monotonic() - started:.1f}s. Password: Demo@1234"))
