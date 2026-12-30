"""Admin configuration for notifications."""

from django.contrib import admin

from .models import Notification, NotificationLog, NotificationPreference


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("title", "recipient", "level", "category", "is_read", "company", "created_at")
    list_filter = ("level", "category", "is_read", "company")
    search_fields = ("title", "message", "recipient__email")


@admin.register(NotificationLog)
class NotificationLogAdmin(admin.ModelAdmin):
    list_display = ("channel", "recipient", "status", "provider", "sent_at", "company")
    list_filter = ("channel", "status", "company")
    search_fields = ("recipient",)


@admin.register(NotificationPreference)
class NotificationPreferenceAdmin(admin.ModelAdmin):
    list_display = ("user", "in_app_enabled", "email_enabled", "sms_enabled", "whatsapp_enabled", "push_enabled")
