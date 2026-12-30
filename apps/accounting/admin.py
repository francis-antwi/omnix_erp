"""Admin configuration for accounting."""

from django.contrib import admin

from .models import Account, Budget, JournalEntry, JournalLine


class JournalLineInline(admin.TabularInline):
    model = JournalLine
    extra = 0
    readonly_fields = ("company",)


@admin.register(Account)
class AccountAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "account_type", "company", "is_active")
    list_filter = ("account_type", "is_active", "company")
    search_fields = ("code", "name")


@admin.register(JournalEntry)
class JournalEntryAdmin(admin.ModelAdmin):
    list_display = ("number", "date", "description", "source", "status", "company")
    list_filter = ("status", "source", "company")
    search_fields = ("number", "description", "reference")
    inlines = [JournalLineInline]


@admin.register(Budget)
class BudgetAdmin(admin.ModelAdmin):
    list_display = ("name", "account", "start_date", "end_date", "amount", "company")
    list_filter = ("company",)
