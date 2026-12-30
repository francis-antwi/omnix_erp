"""Admin configuration for procurement."""

from django.contrib import admin

from .models import GoodsReceivedNote, GRNItem, PurchaseOrder, PurchaseOrderItem, RFQ, RFQItem, SupplierRating, VendorPayment


class PurchaseOrderItemInline(admin.TabularInline):
    model = PurchaseOrderItem
    extra = 0


class GRNItemInline(admin.TabularInline):
    model = GRNItem
    extra = 0


@admin.register(PurchaseOrder)
class PurchaseOrderAdmin(admin.ModelAdmin):
    list_display = ("number", "supplier", "warehouse", "order_date", "status", "total", "company")
    list_filter = ("status", "company")
    search_fields = ("number", "supplier__name")
    inlines = [PurchaseOrderItemInline]


@admin.register(GoodsReceivedNote)
class GRNAdmin(admin.ModelAdmin):
    list_display = ("number", "purchase_order", "warehouse", "received_date", "company")
    list_filter = ("company",)
    inlines = [GRNItemInline]


class GenericProcurementAdmin(admin.ModelAdmin):
    list_per_page = 25
    list_filter = ("company",)


for _model in [RFQ, RFQItem, VendorPayment, SupplierRating]:
    admin.site.register(_model, GenericProcurementAdmin)
