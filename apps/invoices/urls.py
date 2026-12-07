from django.urls import path

from . import views

app_name = "invoices"
urlpatterns = [
    path("", views.invoice_list, name="list"),
    path("new/", views.invoice_create, name="create"),
    path("<int:pk>/", views.invoice_detail, name="detail"),
    path("<int:pk>/release/", views.release_view, name="release"),
    path("<int:pk>/resolve/", views.resolve_view, name="resolve"),
]
