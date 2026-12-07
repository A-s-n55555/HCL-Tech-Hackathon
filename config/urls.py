"""
Root URL configuration. Owner: M1.

Every app include exists from Phase 0; owners only edit their own app's urls.py / api_urls.py.
"""
from django.contrib import admin
from django.urls import include, path

from apps.core.views import healthz

urlpatterns = [
    path("admin/", admin.site.urls),
    path("healthz/", healthz, name="healthz"),
    # Server-rendered pages
    path("", include("apps.accounts.urls")),
    path("catalogue/", include("apps.catalog.urls")),
    path("assistant/", include("apps.assistant.urls")),
    path("requisitions/", include("apps.procurement.urls")),
    path("purchase-orders/", include("apps.orders.urls")),
    path("invoices/", include("apps.invoices.urls")),
    path("ask/", include("apps.knowledge.urls")),
    # JSON endpoints (fetch() from the pages; session auth + CSRF)
    path("api/catalog/", include("apps.catalog.api_urls")),
    path("api/ai/assistant/", include("apps.assistant.api_urls")),
    path("api/ai/knowledge/", include("apps.knowledge.api_urls")),
]

handler403 = "apps.core.views.permission_denied"
handler404 = "apps.core.views.page_not_found"
handler500 = "apps.core.views.server_error"
