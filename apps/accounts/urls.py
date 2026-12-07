"""Page URLs for accounts. Owner: M1."""
from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("", views.home_redirect, name="home"),
    path("register/", views.register_company_view, name="register"),
    path("login/", views.LoginView.as_view(), name="login"),
    path("logout/", views.LogoutView.as_view(), name="logout"),
    path("company/", views.company_admin, name="company"),
    path("profile/", views.profile, name="profile"),
]
