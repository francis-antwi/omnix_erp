"""Web URLs and module registry for POS."""

from apps.core.crud import crud_urlpatterns
from apps.core.registry import Module, register_modules

from .models import PosOrder, PosSession
from .views import checkout_api, order_receipt, terminal
from django.urls import path

app_name = "pos"

MODULES = register_modules(
    [
        Module(app_label="pos", slug="sessions", model=PosSession, label="POS Session", icon="bi-shop", columns=[("number", "Number"), ("warehouse", "Warehouse"), ("cashier", "Cashier"), ("opening_float", "Opening float"), ("expected_cash", "Expected cash"), ("status", "Status")], search_fields=["number"]),
        Module(app_label="pos", slug="orders", model=PosOrder, label="POS Order", icon="bi-bag", read_only=True, columns=[("number", "Number"), ("session", "Session"), ("invoice", "Invoice"), ("total", "Total"), ("payment_method", "Payment"), ("status", "Status")], search_fields=["number"]),
    ]
)

urlpatterns = crud_urlpatterns(MODULES) + [
    path("terminal/", terminal, name="terminal"),
    path("checkout/", checkout_api, name="checkout_api"),
    path("orders/<int:pk>/receipt/", order_receipt, name="order_receipt"),
]
