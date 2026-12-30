"""Admin configuration for integrations."""

from django.contrib import admin

from .models import Integration, IntegrationLog, WebhookEndpoint


@admin.register(Integration)
class IntegrationAdmin(admin.ModelAdmin):
    list_display = ("name", "provider", "category", "is_active", "status", "company")
    list_filter = ("category", "is_active", "company")


@admin.register(WebhookEndpoint)
class WebhookEndpointAdmin(admin.ModelAdmin):
    list_display = ("name", "url", "is_active", "last_triggered_at", "company")
    list_filter = ("is_active", "company")


@admin.register(IntegrationLog)
class IntegrationLogAdmin(admin.ModelAdmin):
    list_display = ("action", "status", "message", "company", "created_at")
    list_filter = ("status", "company")
