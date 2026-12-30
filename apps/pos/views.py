"""POS web views: terminal page and JSON checkout endpoint."""

import json

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.core.exceptions import ERPError
from apps.core.permissions import require_perm
from apps.inventory.models import Product

from . import services
from .models import PosOrder, PosSession


@login_required
@require_perm("pos.view")
def terminal(request):
    """Render the POS terminal for the active company's open sessions."""
    sessions = PosSession.objects.filter(status="open").select_related("warehouse")
    products = Product.objects.filter(is_active=True, product_type="goods").order_by("name")
    return render(request, "pos/terminal.html", {"sessions": sessions, "products": products, "recent_orders": PosOrder.objects.select_related("invoice")[:10]})


@login_required
@require_POST
@require_perm("pos.create")
def checkout_api(request):
    """JSON checkout endpoint used by the POS terminal."""
    try:
        payload = json.loads(request.body or b"{}")
    except json.JSONDecodeError:
        return JsonResponse({"detail": "Invalid JSON body."}, status=400)
    session = PosSession.objects.filter(pk=payload.get("session_id")).first()
    if session is None:
        return JsonResponse({"detail": "Select an open POS session."}, status=400)
    try:
        order = services.checkout(
            session,
            items=payload.get("items") or [],
            payment_method=payload.get("payment_method", "cash"),
            amount_tendered=payload.get("amount_tendered"),
            user=request.user,
        )
    except ERPError as exc:
        return JsonResponse({"detail": str(exc)}, status=400)
    return JsonResponse({
        "order_id": order.pk,
        "order_number": order.number,
        "invoice_number": order.invoice.number if order.invoice else "",
        "total": str(order.total),
        "change": str(order.change_amount),
        "receipt_url": reverse("pos:order_receipt", args=[order.pk]),
    })


@login_required
@require_perm("pos.view")
def order_receipt(request, pk):
    """Printable thermal receipt for a POS order (58 mm or 80 mm roll)."""
    order = get_object_or_404(
        PosOrder.objects.select_related("session", "session__cashier", "invoice", "customer", "company"),
        pk=pk,
    )
    width = 58 if request.GET.get("width") == "58" else 80
    return render(
        request,
        "pos/receipt.html",
        {
            "order": order,
            "items": order.items.select_related("product"),
            "company": order.company,
            "cashier": order.session.cashier or order.created_by,
            "paper_width": width,
            "autoprint": request.GET.get("autoprint") in {"1", "true", "yes"},
        },
    )
