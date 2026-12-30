"""Sales web views: document detail pages with line entry and workflow actions."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.core.crud import ModuleDetailView, style_form
from apps.core.exceptions import ERPError
from apps.core.permissions import require_perm

from . import services
from .forms import LineItemForm
from .models import CreditNote, CreditNoteItem, Quotation, QuotationItem, SalesInvoice, SalesInvoiceItem, SalesOrder, SalesOrderItem


def _item_form(request):
    form = LineItemForm(company=getattr(request, "company", None))
    style_form(form)
    return form


class InvoiceDetailView(ModuleDetailView):
    """Invoice detail with items, payments and action buttons."""

    template_name = "sales/invoice_detail.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["items"] = self.object.items.select_related("product")
        context["payments"] = self.object.payments.all()
        context["item_form"] = _item_form(self.request)
        return context


class QuotationDetailView(ModuleDetailView):
    """Quotation detail with items and line entry."""

    template_name = "sales/quotation_detail.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["items"] = self.object.items.select_related("product")
        context["item_form"] = _item_form(self.request)
        return context


class OrderDetailView(ModuleDetailView):
    """Sales order detail with items and line entry."""

    template_name = "sales/order_detail.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["items"] = self.object.items.select_related("product")
        context["item_form"] = _item_form(self.request)
        return context


class CreditNoteDetailView(ModuleDetailView):
    """Credit note detail with items and line entry."""

    template_name = "sales/credit_note_detail.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["items"] = self.object.items.select_related("product")
        context["item_form"] = _item_form(self.request)
        return context


def _add_item_to(request, doc, item_model, fk_name: str, recalc) -> None:
    form = LineItemForm(request.POST, company=request.company)
    if not form.is_valid():
        errors = "; ".join(f"{k}: {', '.join(v)}" for k, v in form.errors.items())
        messages.error(request, f"Could not add the line: {errors}")
        return
    data = form.cleaned_data
    allowed = {f.name for f in item_model._meta.fields}
    payload = {
        "product": data.get("product"),
        "description": data.get("description") or "",
        "quantity": data.get("quantity"),
        "unit_price": data.get("unit_price"),
        "discount_percent": data.get("discount_percent") or 0,
        "tax_rate": data.get("tax_rate") or 0,
    }
    payload = {key: value for key, value in payload.items() if key in allowed}
    item_model.all_objects.create(company=doc.company, created_by=request.user, **{fk_name: doc}, **payload)
    recalc(doc)
    messages.success(request, "Line added.")


@login_required
@require_perm("sales.view")
def invoice_receipt(request, pk):
    """Printable thermal receipt for a sales invoice (58 mm or 80 mm roll)."""
    invoice = get_object_or_404(SalesInvoice.objects.select_related("customer", "company", "warehouse"), pk=pk)
    width = 58 if request.GET.get("width") == "58" else 80
    return render(
        request,
        "sales/receipt.html",
        {
            "invoice": invoice,
            "items": invoice.items.select_related("product"),
            "company": invoice.company,
            "paper_width": width,
            "autoprint": request.GET.get("autoprint") in {"1", "true", "yes"},
        },
    )


@login_required
@require_POST
@require_perm("sales.update")
def invoice_add_item(request, pk):
    """Add a line to a draft invoice."""
    invoice = get_object_or_404(SalesInvoice, pk=pk)
    _add_item_to(request, invoice, SalesInvoiceItem, "invoice", services.recalc_sales_invoice)
    return redirect("sales_invoices_detail", pk=invoice.pk)


@login_required
@require_POST
@require_perm("sales.update")
def invoice_post(request, pk):
    """Post a draft invoice."""
    invoice = get_object_or_404(SalesInvoice, pk=pk)
    try:
        services.post_sales_invoice(invoice, request.user)
        messages.success(request, f"Invoice {invoice.number} posted.")
    except ERPError as exc:
        messages.error(request, str(exc))
    return redirect("sales_invoices_detail", pk=invoice.pk)


@login_required
@require_POST
@require_perm("sales.update")
def quotation_add_item(request, pk):
    """Add a line to a quotation."""
    quotation = get_object_or_404(Quotation, pk=pk)
    _add_item_to(request, quotation, QuotationItem, "quotation", services.recalc_quotation)
    return redirect("sales_quotations_detail", pk=quotation.pk)


@login_required
@require_POST
@require_perm("sales.update")
def quotation_convert(request, pk):
    """Convert a quotation to a sales order."""
    quotation = get_object_or_404(Quotation, pk=pk)
    try:
        order = services.convert_quotation(quotation, request.user)
        messages.success(request, f"Sales order {order.number} created from {quotation.number}.")
        return redirect("sales_orders_detail", pk=order.pk)
    except ERPError as exc:
        messages.error(request, str(exc))
        return redirect("sales_quotations_detail", pk=quotation.pk)


@login_required
@require_POST
@require_perm("sales.update")
def order_add_item(request, pk):
    """Add a line to a sales order."""
    order = get_object_or_404(SalesOrder, pk=pk)
    _add_item_to(request, order, SalesOrderItem, "order", services.recalc_sales_order)
    return redirect("sales_orders_detail", pk=order.pk)


@login_required
@require_POST
@require_perm("sales.update")
def order_confirm(request, pk):
    """Confirm a draft sales order."""
    order = get_object_or_404(SalesOrder, pk=pk)
    try:
        services.confirm_sales_order(order, request.user)
        messages.success(request, f"Order {order.number} confirmed.")
    except ERPError as exc:
        messages.error(request, str(exc))
    return redirect("sales_orders_detail", pk=order.pk)


@login_required
@require_POST
@require_perm("sales.create")
def order_invoice(request, pk):
    """Create an invoice from a confirmed order."""
    order = get_object_or_404(SalesOrder, pk=pk)
    try:
        invoice = services.create_invoice_from_order(order, request.user)
        messages.success(request, f"Draft invoice {invoice.number} created.")
        return redirect("sales_invoices_detail", pk=invoice.pk)
    except ERPError as exc:
        messages.error(request, str(exc))
        return redirect("sales_orders_detail", pk=order.pk)


@login_required
@require_POST
@require_perm("sales.update")
def credit_note_add_item(request, pk):
    """Add a line to a draft credit note."""
    note = get_object_or_404(CreditNote, pk=pk)
    _add_item_to(request, note, CreditNoteItem, "credit_note", services.recalc_credit_note)
    return redirect("sales_credit-notes_detail", pk=note.pk)


@login_required
@require_POST
@require_perm("sales.update")
def credit_note_post(request, pk):
    """Post a draft credit note."""
    note = get_object_or_404(CreditNote, pk=pk)
    try:
        services.post_credit_note(note, request.user)
        messages.success(request, f"Credit note {note.number} posted.")
    except ERPError as exc:
        messages.error(request, str(exc))
    return redirect("sales_credit-notes_detail", pk=note.pk)
