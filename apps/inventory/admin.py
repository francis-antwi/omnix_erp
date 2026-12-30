"""Admin configuration for inventory."""

from django.contrib import admin

from .models import Product, ProductCategory, StockItem, StockMove, StockTransfer


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("sku", "name", "category", "sale_price", "cost_price", "reorder_level", "is_active", "company")
    list_filter = ("product_type", "is_active", "company", "category")
    search_fields = ("sku", "name", "barcode")


@admin.register(StockItem)
class StockItemAdmin(admin.ModelAdmin):
    list_display = ("product", "warehouse", "batch_number", "quantity", "unit_cost", "expiry_date")
    list_filter = ("warehouse", "company")
    search_fields = ("product__name", "product__sku", "batch_number")


@admin.register(StockMove)
class StockMoveAdmin(admin.ModelAdmin):
    """Stock history is read-only. Corrections are recorded as adjustments."""

    list_display = ("product", "warehouse", "move_type", "quantity", "reason", "reference", "moved_at")
    list_filter = ("move_type", "warehouse", "company")
    search_fields = ("reference", "reason", "product__name")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(StockTransfer)
class StockTransferAdmin(admin.ModelAdmin):
    list_display = ("number", "product", "from_warehouse", "to_warehouse", "quantity", "status")
    list_filter = ("status", "company")


admin.site.register(ProductCategory)
