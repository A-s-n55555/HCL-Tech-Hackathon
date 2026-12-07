from django.urls import path

from . import api_views

app_name = "assistant_api"
urlpatterns = [
    path("", api_views.ask, name="ask"),
    path("add-to-requisition/", api_views.add_to_requisition, name="add_to_requisition"),
]
