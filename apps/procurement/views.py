"""Procurement web views: PO detail and workflow actions."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.http import require_POST

from apps.core.crud import ModuleDetailView
from apps.core.exceptions import ERPError
from apps.core.permissions import require_perm

from . import services
from .models import PurchaseOrder


class PurchaseOrderDetailView(ModuleDetailView):
    """Purchase order detail with items, GRNs, payments and action buttons."""

    template_name = "procurement/purchase_order_detail.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["items"] = self.object.items.select_related("product")
        context["grns"] = self.object.grns.all()
        context["payments"] = self.object.vendor_payments.all()
        return context


@login_required
@require_POST
@require_perm("procurement.update")
def purchase_order_approve(request, pk):
    """Approve a draft purchase order."""
    order = get_object_or_404(PurchaseOrder, pk=pk)
    try:
        services.approve_purchase_order(order, request.user)
        messages.success(request, f"Purchase order {order.number} approved.")
    except ERPError as exc:
        messages.error(request, str(exc))
    return redirect("procurement_purchase-orders_detail", pk=order.pk)


@login_required
@require_POST
@require_perm("procurement.update")
def purchase_order_receive(request, pk):
    """Receive pending quantities and create a GRN."""
    order = get_object_or_404(PurchaseOrder, pk=pk)
    try:
        grn = services.create_grn_from_po(order, request.user, notes=request.POST.get("notes", ""))
        messages.success(request, f"Goods received note {grn.number} created; stock updated.")
    except ERPError as exc:
        messages.error(request, str(exc))
    return redirect("procurement_purchase-orders_detail", pk=order.pk)
