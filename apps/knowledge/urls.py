"""Page URLs for knowledge (AI-B). Owner: M1."""
from django.urls import path

from . import views

app_name = "knowledge"

urlpatterns = [
    path("", views.ask_page, name="ask"),
    path("documents/", views.document_list, name="documents"),
]
