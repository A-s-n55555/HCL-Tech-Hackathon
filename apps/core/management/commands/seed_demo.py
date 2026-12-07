"""
python manage.py seed_demo [--reset]. STAND-IN written by M2 (owner M1): runs each app's seed(ctx)
in dependency order, skipping apps that have no seed module yet.
"""
from importlib import import_module

from django.core.management import BaseCommand, call_command
from django.db import transaction

ORDER = ["core", "catalog", "procurement", "orders", "invoices", "knowledge"]


class Command(BaseCommand):
    help = "Load synthetic demo data (use --reset to wipe first)."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true")

    def handle(self, *args, reset=False, **options):
        if reset:
            call_command("flush", interactive=False, verbosity=0)
        ctx = {}
        with transaction.atomic():
            for app in ORDER:
                try:
                    module = import_module(f"apps.{app}.seed")
                except ModuleNotFoundError:
                    continue
                module.seed(ctx)
                self.stdout.write(f"seeded {app}")
        self.stdout.write(self.style.SUCCESS("Demo data ready."))
