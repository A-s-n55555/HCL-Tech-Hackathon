from django.urls import path

from . import views

app_name = "procurement"
urlpatterns = [
    path("", views.requisition_list, name="list"),
    path("new/", views.create_requisition, name="create"),
    path("approvals/", views.approvals_inbox, name="inbox"),
    path("approvals/<int:step_id>/decide/", views.decide_view, name="decide"),
    path("<int:pk>/", views.requisition_detail, name="detail"),
    path("<int:pk>/submit/", views.submit_requisition_view, name="submit"),
]
