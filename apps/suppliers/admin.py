"""Admin for suppliers."""

from django.contrib import admin

from .models import Supplier


@admin.register(Supplier)
class SupplierAdmin(admin.ModelAdmin):
    list_display = ("name", "email", "phone", "city", "rating", "is_active", "company")
    list_filter = ("is_active", "company")
    search_fields = ("name", "email", "phone", "tax_id")
