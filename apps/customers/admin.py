"""Admin for customers."""

from django.contrib import admin

from .models import Customer


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ("name", "customer_type", "email", "phone", "city", "is_active", "company")
    list_filter = ("customer_type", "is_active", "company")
    search_fields = ("name", "email", "phone", "tax_id")
