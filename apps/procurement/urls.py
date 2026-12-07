"""Placeholder URLs so cross-app links resolve. STAND-IN (owner M3)."""
from django.http import HttpResponse
from django.urls import path

app_name = "procurement"


def placeholder(request, *args, **kwargs):
    return HttpResponse("Requisitions are built by M3.", status=200)


urlpatterns = [
    path("", placeholder, name="list"),
    path("new/", placeholder, name="create"),
]
