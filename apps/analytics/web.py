"""Web URLs for analytics."""

from django.urls import path

from .views import assistant, overview

app_name = "analytics"

urlpatterns = [
    path("", overview, name="overview"),
    path("assistant/", assistant, name="assistant"),
]
