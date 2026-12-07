"""App config. Owner: M3."""
from django.apps import AppConfig


class OrdersConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.orders"
    label = "orders"
    verbose_name = "Orders"

    def ready(self):
        from . import receivers  # noqa: F401  (connects requisition_approved -> issue_po, I-32)
