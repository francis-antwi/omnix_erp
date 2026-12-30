"""Admin configuration for audit logs."""

from django.contrib import admin

from .models import ActivityLog


@admin.register(ActivityLog)
class ActivityLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "user", "action", "object_repr", "path", "ip_address", "company")
    list_filter = ("action", "company")
    search_fields = ("object_repr", "path", "user__email")
    readonly_fields = ("company", "user", "action", "method", "path", "object_repr", "ip_address", "user_agent", "metadata", "created_at")
