"""Admin configuration for POS."""

from django.contrib import admin

from .models import PosOrder, PosOrderItem, PosSession


class PosOrderItemInline(admin.TabularInline):
    model = PosOrderItem
    extra = 0


@admin.register(PosSession)
class PosSessionAdmin(admin.ModelAdmin):
    list_display = ("number", "warehouse", "cashier", "status", "opening_float", "expected_cash", "closing_cash", "company")
    list_filter = ("status", "company")


@admin.register(PosOrder)
class PosOrderAdmin(admin.ModelAdmin):
    list_display = ("number", "session", "invoice", "total", "payment_method", "status", "company")
    list_filter = ("payment_method", "status", "company")
    inlines = [PosOrderItemInline]
