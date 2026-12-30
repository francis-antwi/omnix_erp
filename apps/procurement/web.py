"""Web URLs and module registry for procurement."""

from django.urls import path

from apps.core.crud import crud_urlpatterns
from apps.core.registry import Module, register_modules

from . import services
from .models import GoodsReceivedNote, PurchaseOrder, RFQ, SupplierRating, VendorPayment
from .views import PurchaseOrderDetailView, purchase_order_approve, purchase_order_receive

app_name = "procurement"


def create_vendor_payment(form, request):
    """Save a vendor payment from the generic module and post it to the ledger."""
    payment = form.save(commit=False)
    payment.company = request.company
    payment.created_by = request.user if request.user.is_authenticated else None
    payment.save()
    services.record_vendor_payment(payment, request.user)
    return payment


def create_supplier_rating(form, request):
    """Save a supplier rating and refresh the supplier average."""
    rating = form.save(commit=False)
    rating.company = request.company
    rating.created_by = request.user if request.user.is_authenticated else None
    rating.rated_by = request.user if request.user.is_authenticated else None
    return services.rate_supplier(rating)


MODULES = register_modules(
    [
        Module(app_label="procurement", slug="rfqs", model=RFQ, label="RFQ", icon="bi-envelope-paper", columns=[("number", "Number"), ("title", "Title"), ("supplier", "Supplier"), ("issue_date", "Issued"), ("deadline", "Deadline"), ("status", "Status")], search_fields=["number", "title"]),
        Module(app_label="procurement", slug="purchase-orders", model=PurchaseOrder, label="Purchase Order", icon="bi-cart-check", detail_view=PurchaseOrderDetailView, columns=[("number", "Number"), ("supplier", "Supplier"), ("order_date", "Date"), ("total", "Total"), ("status", "Status")], search_fields=["number", "supplier__name"]),
        Module(app_label="procurement", slug="grns", model=GoodsReceivedNote, label="Goods Received Note", icon="bi-box-arrow-in-down", read_only=True, columns=[("number", "Number"), ("purchase_order", "PO"), ("warehouse", "Warehouse"), ("received_date", "Received"), ("received_by", "By")], search_fields=["number", "purchase_order__number"]),
        Module(app_label="procurement", slug="vendor-payments", model=VendorPayment, label="Vendor Payment", icon="bi-credit-card", create_service=create_vendor_payment, columns=[("number", "Number"), ("supplier", "Supplier"), ("purchase_order", "PO"), ("payment_date", "Date"), ("amount", "Amount"), ("method", "Method")], search_fields=["number", "reference", "supplier__name"]),
        Module(app_label="procurement", slug="supplier-ratings", model=SupplierRating, label="Supplier Rating", icon="bi-star-half", create_service=create_supplier_rating, columns=[("supplier", "Supplier"), ("purchase_order", "PO"), ("quality", "Quality"), ("delivery", "Delivery"), ("price", "Price")], search_fields=["supplier__name", "comments"]),
    ]
)

urlpatterns = crud_urlpatterns(MODULES) + [
    path("purchase-orders/<int:pk>/approve/", purchase_order_approve, name="purchase_order_approve"),
    path("purchase-orders/<int:pk>/receive/", purchase_order_receive, name="purchase_order_receive"),
]
