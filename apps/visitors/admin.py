"""Admin configuration for visitors."""

from django.contrib import admin

from .models import Visit, Visitor


@admin.register(Visit)
class VisitAdmin(admin.ModelAdmin):
    list_display = ("visitor", "host", "purpose", "scheduled_start", "status", "check_in", "check_out", "company")
    list_filter = ("status", "company")
    search_fields = ("visitor__full_name", "purpose")


@admin.register(Visitor)
class VisitorAdmin(admin.ModelAdmin):
    list_display = ("full_name", "company_name", "phone", "email", "company")
    list_filter = ("company",)
    search_fields = ("full_name", "email", "phone", "company_name")
