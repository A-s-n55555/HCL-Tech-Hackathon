from django.http import HttpResponse
from django.urls import path

app_name = "assistant"
urlpatterns = [path("", lambda request: HttpResponse("AI-A page: coming in the next commit."), name="page")]
