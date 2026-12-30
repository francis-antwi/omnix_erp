"""Web URLs for notifications."""

from django.urls import path

from .views import notification_list, notification_mark_all_read, notification_mark_read, notification_preferences

app_name = "notifications"

urlpatterns = [
    path("", notification_list, name="list"),
    path("<int:pk>/read/", notification_mark_read, name="mark_read"),
    path("read-all/", notification_mark_all_read, name="mark_all_read"),
    path("preferences/", notification_preferences, name="preferences"),
]
