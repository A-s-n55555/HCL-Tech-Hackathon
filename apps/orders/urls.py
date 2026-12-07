from django.urls import path

from . import views

app_name = "orders"
urlpatterns = [
    path("", views.po_list, name="list"),
    path("<int:pk>/", views.po_detail, name="detail"),
    path("<int:pk>/receive/", views.record_receipt_view, name="receive"),
]
