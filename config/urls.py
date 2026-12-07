"""
Root URLs. STAND-IN written by M2 so the M2 apps can run and be tested before M1's Phase 0 skeleton exists.
Owner of the real file: M1. On merge, M1's version wins: take theirs and delete this note.
Every app include exists from Phase 0, as agreed in section 3.8 of the Team guide.
"""
from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path
from django.views.generic import RedirectView

urlpatterns = [
    path("", RedirectView.as_view(url="/catalogue/", permanent=False)),
    path("login/", auth_views.LoginView.as_view(template_name="standin/login.html"), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("admin/", admin.site.urls),
    path("catalogue/", include("apps.catalog.urls")),
    path("assistant/", include("apps.assistant.urls")),
    path("requisitions/", include("apps.procurement.urls")),
    path("api/catalog/", include("apps.catalog.api_urls")),
    path("api/ai/assistant/", include("apps.assistant.api_urls")),
]
