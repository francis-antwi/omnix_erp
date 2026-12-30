"""Admin for warehouses."""

from django.contrib import admin

from .models import Warehouse


@admin.register(Warehouse)
class WarehouseAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "city", "is_default", "is_active", "company")
    list_filter = ("is_default", "is_active", "company")
    search_fields = ("name", "code", "city")
