"""JSON API URLs for knowledge (AI-B). Owner: M1."""
from django.urls import path

from . import api_views

app_name = "knowledge_api"

urlpatterns = [
    path("ask/", api_views.ask, name="ask"),
    path("follow-up/", api_views.follow_up, name="follow_up"),
    path("documents/", api_views.documents, name="documents"),
    path("documents/<int:pk>/reindex/", api_views.reindex, name="reindex"),
]
