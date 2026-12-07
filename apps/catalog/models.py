"""
Contract catalogue models (owner M2). Field definitions follow section 6 of the design document.

The catalogue is global (one CatalogItem per SKU); prices are per company through ContractPrice,
so a buyer only ever sees prices from their own company's contract (PH-B2, scenario 4).
"""
from django.conf import settings
from django.db import models
from django.db.models import Q


class Supplier(models.Model):
    code = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=150)
    gstin = models.CharField(max_length=15, blank=True)
    email = models.EmailField(blank=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return self.name


class CatalogItem(models.Model):
    class Category(models.TextChoices):
        LAPTOP = "LAPTOP", "Laptop"
        MONITOR = "MONITOR", "Monitor"
        DOCK = "DOCK", "Dock"
        CHAIR = "CHAIR", "Chair"
        PAPER = "PAPER", "Paper"
        HEADSET = "HEADSET", "Headset"
        STORAGE = "STORAGE", "Storage"
        PRINTER = "PRINTER", "Printer"
        FURNITURE = "FURNITURE", "Furniture"
        OTHER = "OTHER", "Other"

    sku = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=150, db_index=True)
    category = models.CharField(max_length=20, choices=Category.choices, db_index=True)
    key_specs = models.CharField(max_length=200, blank=True)
    specifications = models.JSONField(default=dict, blank=True)
    list_price = models.DecimalField(max_digits=12, decimal_places=2)
    stock_qty = models.PositiveIntegerField(default=0)
    lead_time_days = models.PositiveSmallIntegerField(default=3)
    restock_days = models.PositiveSmallIntegerField(default=10)
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, related_name="items")
    datasheet = models.FileField(upload_to="datasheets/", null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["sku"]
        constraints = [models.CheckConstraint(condition=Q(list_price__gt=0), name="catalogitem_list_price_gt_0")]

    def __str__(self):
        return f"{self.sku} {self.name}"


class ContractPrice(models.Model):
    """One tier row of one company's contract price for one item: min_qty..max_qty (null = open-ended)."""

    organization = models.ForeignKey("core.Organization", on_delete=models.CASCADE, related_name="contract_prices")
    item = models.ForeignKey(CatalogItem, on_delete=models.CASCADE, related_name="contract_prices")
    min_qty = models.PositiveIntegerField()
    max_qty = models.PositiveIntegerField(null=True, blank=True)
    unit_price = models.DecimalField(max_digits=12, decimal_places=2)
    valid_from = models.DateField()
    valid_to = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["item_id", "min_qty"]
        indexes = [models.Index(fields=["organization", "item"], name="contractprice_org_item")]
        constraints = [
            models.UniqueConstraint(fields=["organization", "item", "min_qty", "valid_from"], name="uniq_contract_tier"),
            models.CheckConstraint(condition=Q(unit_price__gt=0), name="contractprice_unit_price_gt_0"),
            models.CheckConstraint(condition=Q(min_qty__gte=1), name="contractprice_min_qty_gte_1"),
            models.CheckConstraint(condition=Q(max_qty__isnull=True) | Q(max_qty__gte=models.F("min_qty")),
                                   name="contractprice_max_gte_min"),
        ]

    def __str__(self):
        upper = self.max_qty if self.max_qty is not None else "+"
        return f"{self.organization_id}:{self.item.sku} {self.min_qty}-{upper} @ {self.unit_price}"


class Cart(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="cart")
    organization = models.ForeignKey("core.Organization", on_delete=models.CASCADE)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Cart of {self.user}"


class CartItem(models.Model):
    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name="items")
    item = models.ForeignKey(CatalogItem, on_delete=models.PROTECT)
    quantity = models.PositiveIntegerField()

    class Meta:
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(fields=["cart", "item"], name="uniq_cart_item"),
            models.CheckConstraint(condition=Q(quantity__gte=1), name="cartitem_quantity_gte_1"),
        ]
