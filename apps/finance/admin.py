"""Admin configuration for finance."""

from django.contrib import admin

from .models import BankAccount, BankReconciliation, ExpenseClaim


@admin.register(BankAccount)
class BankAccountAdmin(admin.ModelAdmin):
    list_display = ("name", "bank_name", "account_number", "currency", "is_active", "company")
    list_filter = ("is_active", "company")
    search_fields = ("name", "bank_name", "account_number")


@admin.register(BankReconciliation)
class BankReconciliationAdmin(admin.ModelAdmin):
    list_display = ("bank_account", "statement_date", "closing_balance", "book_balance", "difference", "status", "company")
    list_filter = ("status", "company")


@admin.register(ExpenseClaim)
class ExpenseClaimAdmin(admin.ModelAdmin):
    list_display = ("number", "title", "employee", "category", "amount", "status", "company")
    list_filter = ("status", "category", "company")
    search_fields = ("number", "title")
