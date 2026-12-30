"""Admin configuration for sales."""

from django.contrib import admin

from .models import (
    CreditNote, CreditNoteItem, CustomerPayment, Quotation, QuotationItem,
    SalesInvoice, SalesInvoiceItem, SalesOrder, SalesOrderItem,
)


class QuotationItemInline(admin.TabularInline):
    model = QuotationItem
    extra = 0


class SalesOrderItemInline(admin.TabularInline):
    model = SalesOrderItem
    extra = 0


class SalesInvoiceItemInline(admin.TabularInline):
    model = SalesInvoiceItem
    extra = 0


class CreditNoteItemInline(admin.TabularInline):
    model = CreditNoteItem
    extra = 0


@admin.register(Quotation)
class QuotationAdmin(admin.ModelAdmin):
    list_display = ("number", "customer", "date", "status", "total", "company")
    list_filter = ("status", "company")
    search_fields = ("number", "customer__name")
    inlines = [QuotationItemInline]


@admin.register(SalesOrder)
class SalesOrderAdmin(admin.ModelAdmin):
    list_display = ("number", "customer", "order_date", "status", "total", "company")
    list_filter = ("status", "company")
    search_fields = ("number", "customer__name")
    inlines = [SalesOrderItemInline]


@admin.register(SalesInvoice)
class SalesInvoiceAdmin(admin.ModelAdmin):
    list_display = ("number", "customer", "invoice_date", "due_date", "status", "total", "amount_paid", "company")
    list_filter = ("status", "company")
    search_fields = ("number", "customer__name")
    inlines = [SalesInvoiceItemInline]


@admin.register(CreditNote)
class CreditNoteAdmin(admin.ModelAdmin):
    list_display = ("number", "invoice", "date", "status", "total", "company")
    list_filter = ("status", "company")
    inlines = [CreditNoteItemInline]


@admin.register(CustomerPayment)
class CustomerPaymentAdmin(admin.ModelAdmin):
    list_display = ("number", "customer", "invoice", "payment_date", "amount", "method", "company")
    list_filter = ("method", "company")
    search_fields = ("number", "reference", "customer__name")
