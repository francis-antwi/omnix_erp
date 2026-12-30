"""Admin for site settings."""

from django.contrib import admin

from .models import SiteSetting


@admin.register(SiteSetting)
class SiteSettingAdmin(admin.ModelAdmin):
    list_display = ("company", "site_name", "primary_color", "default_theme", "enable_ai")
    search_fields = ("company__name", "site_name")
