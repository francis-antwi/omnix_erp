"""Web URLs and module registry for inventory."""

from django.urls import path

from apps.core.crud import crud_urlpatterns
from apps.core.registry import Module, register_modules
from apps.core.search import register_search

from .forms import ProductForm
from .models import Product, ProductCategory, StockItem, StockMove, StockTransfer
from .services import save_product
from .views import (
    ProductDetailView,
    ProductListView,
    StockListView,
    StockMovementListView,
    TransferDetailView,
    product_import,
    product_label,
    stock_add,
    stock_adjust,
    stock_import,
    stock_set_level,
    stock_transfer,
    transfer_complete,
    transfer_dispatch,
    transfer_receive,
)

app_name = "inventory"

MOVES_MODULE = Module(app_label="inventory", slug="moves", model=StockMove, label="Stock Move", icon="bi-arrow-down-up", read_only=True, list_view=StockMovementListView, columns=[("product", "Product"), ("warehouse", "Warehouse"), ("move_type", "Type"), ("quantity", "Change"), ("reason", "Reason"), ("reference", "Reference"), ("moved_at", "When")], search_fields=["reference", "reason", "product__name"], description="Stock movement history. Never changed or deleted.")

MODULES = register_modules(
    [
        Module(app_label="inventory", slug="products", model=Product, label="Product", icon="bi-box-seam", form_class=ProductForm, create_service=save_product, update_service=save_product, list_view=ProductListView, detail_view=ProductDetailView, columns=[("sku", "SKU"), ("name", "Name"), ("category", "Category"), ("sale_price", "Sale price"), ("cost_price", "Cost"), ("in_stock", "Stock"), ("is_active", "Active")], search_fields=["name", "sku", "barcode"], description="Products and services.", import_url_name="inventory_products_import"),
        Module(app_label="inventory", slug="categories", model=ProductCategory, label="Product Category", icon="bi-tags", search_fields=["name"]),
        Module(app_label="inventory", slug="stock", model=StockItem, label="Stock Level", icon="bi-stack", read_only=True, list_view=StockListView, columns=[("product", "Product"), ("warehouse", "Warehouse"), ("batch_number", "Batch"), ("quantity", "On hand"), ("unit_cost", "Unit cost"), ("expiry_date", "Expiry")], search_fields=["product__name", "product__sku", "product__barcode", "batch_number"], description="Stock on hand per warehouse and batch.", import_url_name="inventory_stock_import"),
        MOVES_MODULE,
        Module(app_label="inventory", slug="transfers", model=StockTransfer, label="Stock Transfer", icon="bi-truck", detail_view=TransferDetailView, columns=[("number", "Number"), ("product", "Product"), ("from_warehouse", "From"), ("to_warehouse", "To"), ("quantity", "Quantity"), ("status", "Status")], search_fields=["number", "product__name"]),
    ]
)

register_search(Product, ["name", "sku", "barcode"], "Products", "inventory_products_detail", "inventory")

urlpatterns = crud_urlpatterns(MODULES) + [
    path("products/import/", product_import, name="inventory_products_import"),
    path("stock/import/", stock_import, name="inventory_stock_import"),
    path("stock/add/", stock_add, name="inventory_stock_add"),
    path("stock/set-level/", stock_set_level, name="inventory_stock_set_level"),
    path("stock/adjust/", stock_adjust, name="inventory_stock_adjust"),
    path("stock/transfer/", stock_transfer, name="inventory_stock_transfer"),
    path("stock/movements/", StockMovementListView.as_view(module=MOVES_MODULE), name="inventory_stock_movements"),
    path("products/<int:pk>/label/", product_label, name="product_label"),
    path("transfers/<int:pk>/complete/", transfer_complete, name="transfer_complete"),
    path("transfers/<int:pk>/dispatch/", transfer_dispatch, name="transfer_dispatch"),
    path("transfers/<int:pk>/receive/", transfer_receive, name="transfer_receive"),
]
