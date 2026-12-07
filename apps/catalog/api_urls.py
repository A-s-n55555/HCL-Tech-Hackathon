from django.urls import path

from . import api_views

app_name = "catalog_api"
urlpatterns = [
    path("items/", api_views.items, name="items"),
    path("items/<str:sku>/price/", api_views.price, name="price"),
    path("cart/", api_views.cart, name="cart"),
    path("cart/items/", api_views.cart_set, name="cart_set"),
]
