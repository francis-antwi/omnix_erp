"""Web URLs and module registry for sales."""

from django.urls import path

from apps.core.crud import crud_urlpatterns
from apps.core.registry import Module, register_modules
from apps.core.search import register_search

from . import services
from .models import CreditNote, CustomerPayment, Quotation, SalesInvoice, SalesOrder
from .views import (
    CreditNoteDetailView, InvoiceDetailView, OrderDetailView, QuotationDetailView,
    credit_note_add_item, credit_note_post, invoice_add_item, invoice_post, invoice_receipt,
    order_add_item, order_confirm, order_invoice, quotation_add_item, quotation_convert,
)

app_name = "sales"


def create_payment_from_form(form, request):
    """Save a customer payment from the generic module and post it to the ledger."""
    payment = form.save(commit=False)
    payment.company = request.company
    payment.created_by = request.user if request.user.is_authenticated else None
    payment.save()
    services.record_customer_payment(payment, request.user)
    return payment


MODULES = register_modules(
    [
        Module(app_label="sales", slug="quotations", model=Quotation, label="Quotation", icon="bi-file-earmark-text", detail_view=QuotationDetailView, columns=[("number", "Number"), ("customer", "Customer"), ("date", "Date"), ("total", "Total"), ("status", "Status")], search_fields=["number", "customer__name"], description="Price quotations."),
        Module(app_label="sales", slug="orders", model=SalesOrder, label="Sales Order", icon="bi-bag-check", detail_view=OrderDetailView, columns=[("number", "Number"), ("customer", "Customer"), ("order_date", "Date"), ("total", "Total"), ("status", "Status")], search_fields=["number", "customer__name"], description="Customer orders."),
        Module(app_label="sales", slug="invoices", model=SalesInvoice, label="Sales Invoice", icon="bi-receipt-cutoff", fields=["customer", "sales_order", "invoice_date", "due_date", "warehouse", "status", "subtotal", "discount_amount", "tax_amount", "total", "amount_paid", "notes"], detail_view=InvoiceDetailView, columns=[("number", "Number"), ("customer", "Customer"), ("invoice_date", "Date"), ("total", "Total"), ("amount_paid", "Paid"), ("status", "Status")], search_fields=["number", "customer__name"], description="Customer invoices."),
        Module(app_label="sales", slug="credit-notes", model=CreditNote, label="Credit Note", icon="bi-arrow-return-left", detail_view=CreditNoteDetailView, columns=[("number", "Number"), ("invoice", "Invoice"), ("date", "Date"), ("total", "Total"), ("status", "Status")], search_fields=["number", "reason", "invoice__number"], description="Returns and adjustments."),
        Module(app_label="sales", slug="payments", model=CustomerPayment, label="Customer Payment", icon="bi-cash-coin", create_service=create_payment_from_form, columns=[("number", "Number"), ("customer", "Customer"), ("invoice", "Invoice"), ("payment_date", "Date"), ("amount", "Amount"), ("method", "Method")], search_fields=["number", "reference", "customer__name"], description="Customer receipts."),
    ]
)

register_search(SalesInvoice, ["number", "notes", "customer__name"], "Sales Invoices", "sales_invoices_detail", "sales")
register_search(Quotation, ["number", "notes", "customer__name"], "Quotations", "sales_quotations_detail", "sales")
register_search(SalesOrder, ["number", "notes", "customer__name"], "Sales Orders", "sales_orders_detail", "sales")

urlpatterns = crud_urlpatterns(MODULES) + [
    path("quotations/<int:pk>/add-item/", quotation_add_item, name="quotation_add_item"),
    path("quotations/<int:pk>/convert/", quotation_convert, name="quotation_convert"),
    path("orders/<int:pk>/add-item/", order_add_item, name="order_add_item"),
    path("orders/<int:pk>/confirm/", order_confirm, name="order_confirm"),
    path("orders/<int:pk>/invoice/", order_invoice, name="order_invoice"),
    path("invoices/<int:pk>/add-item/", invoice_add_item, name="invoice_add_item"),
    path("invoices/<int:pk>/post/", invoice_post, name="invoice_post"),
    path("invoices/<int:pk>/receipt/", invoice_receipt, name="invoice_receipt"),
    path("credit-notes/<int:pk>/add-item/", credit_note_add_item, name="credit_note_add_item"),
    path("credit-notes/<int:pk>/post/", credit_note_post, name="credit_note_post"),
]
