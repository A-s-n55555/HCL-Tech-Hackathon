from django.contrib import admin

from .models import Cart, CartItem, CatalogItem, ContractPrice, Supplier


class ContractPriceInline(admin.TabularInline):
    model = ContractPrice
    extra = 0


@admin.register(CatalogItem)
class CatalogItemAdmin(admin.ModelAdmin):
    list_display = ("sku", "name", "category", "list_price", "stock_qty", "is_active")
    list_filter = ("category", "is_active")
    search_fields = ("sku", "name", "key_specs")
    inlines = [ContractPriceInline]


@admin.register(Supplier)
class SupplierAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "is_active")


class CartItemInline(admin.TabularInline):
    model = CartItem
    extra = 0


@admin.register(Cart)
class CartAdmin(admin.ModelAdmin):
    list_display = ("user", "organization", "updated_at")
    inlines = [CartItemInline]
