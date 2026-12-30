"""Admin configuration for companies, branches and fiscal years."""

from django.contrib import admin

from .models import Branch, Company, FiscalYear


@admin.register(Company)
class CompanyAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "email", "currency", "is_active", "created_at")
    list_filter = ("is_active", "country")
    search_fields = ("name", "email", "tax_id")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Branch)
class BranchAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "company", "city", "is_head_office", "is_active")
    list_filter = ("company", "is_active")
    search_fields = ("name", "code")


@admin.register(FiscalYear)
class FiscalYearAdmin(admin.ModelAdmin):
    list_display = ("name", "company", "start_date", "end_date", "is_closed")
    list_filter = ("company", "is_closed")
