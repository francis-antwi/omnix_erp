"""REST API for procurement."""

from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.routers import DefaultRouter

from apps.core.api import ReadOnlyTenantViewSet, TenantModelSerializer, TenantViewSet
from apps.inventory.models import Product

from . import services
from .models import (
    GoodsReceivedNote, GRNItem, PurchaseOrder, PurchaseOrderItem, RFQ, RFQItem, SupplierRating, VendorPayment,
)


class RFQItemSerializer(TenantModelSerializer):
    class Meta(TenantModelSerializer.Meta):
        model = RFQItem


class RFQSerializer(TenantModelSerializer):
    """RFQ with nested items."""

    items = RFQItemSerializer(many=True, read_only=True)

    class Meta(TenantModelSerializer.Meta):
        model = RFQ
        read_only_fields = ("company", "created_by", "created_at", "updated_at", "number")


class RFQViewSet(TenantViewSet):
    model = RFQ
    serializer_class = RFQSerializer
    filterset_fields = ["status", "supplier"]
    search_fields = ["number", "title", "description"]
    prefetch_related_fields = ("items",)


class PurchaseOrderItemInputSerializer(serializers.Serializer):
    product = serializers.PrimaryKeyRelatedField(queryset=Product.all_objects.all(), required=False, allow_null=True)
    description = serializers.CharField(required=False, allow_blank=True, default="")
    quantity = serializers.DecimalField(max_digits=14, decimal_places=2, required=False, default=1)
    unit_cost = serializers.DecimalField(max_digits=14, decimal_places=2, required=False, default=0)
    tax_rate = serializers.DecimalField(max_digits=5, decimal_places=2, required=False, default=0)


class PurchaseOrderItemSerializer(TenantModelSerializer):
    product_name = serializers.CharField(source="product.name", read_only=True, default="")

    class Meta(TenantModelSerializer.Meta):
        model = PurchaseOrderItem
        read_only_fields = ("company", "created_by", "created_at", "updated_at", "line_total", "received_quantity")


class PurchaseOrderSerializer(TenantModelSerializer):
    """Purchase order with items and payment figures."""

    items = PurchaseOrderItemSerializer(many=True, read_only=True)
    input_items = PurchaseOrderItemInputSerializer(many=True, write_only=True, required=False)
    supplier_name = serializers.CharField(source="supplier.name", read_only=True)
    paid_amount = serializers.DecimalField(max_digits=16, decimal_places=2, read_only=True)
    balance_due = serializers.DecimalField(max_digits=16, decimal_places=2, read_only=True)

    class Meta(TenantModelSerializer.Meta):
        model = PurchaseOrder
        read_only_fields = ("company", "created_by", "created_at", "updated_at", "number", "status", "subtotal", "tax_amount", "total")


class PurchaseOrderViewSet(TenantViewSet):
    """Purchase orders with approve and receive (GRN) actions."""

    model = PurchaseOrder
    serializer_class = PurchaseOrderSerializer
    filterset_fields = ["status", "supplier", "warehouse", "order_date"]
    search_fields = ["number", "supplier__name", "notes"]
    ordering_fields = ["order_date", "total"]
    prefetch_related_fields = ("items",)
    action_permissions = {"approve": "procurement.update", "receive": "procurement.update"}

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        items = data.pop("input_items", None) or []
        company = self.get_company()
        if company is None:
            return Response({"detail": "No company in scope."}, status=400)
        for item in items:
            product = item.get("product")
            if product is not None and product.company_id != company.pk:
                return Response({"input_items": ["A product belongs to a different company."]}, status=400)
            if not item.get("description") and product is not None:
                item["description"] = product.name
        try:
            order = PurchaseOrder.all_objects.create(
                company=company,
                created_by=request.user,
                supplier=data.get("supplier"),
                warehouse=data.get("warehouse"),
                order_date=data.get("order_date") or __import__("datetime").date.today(),
                expected_date=data.get("expected_date"),
                notes=data.get("notes", ""),
            )
            for item in items:
                PurchaseOrderItem.all_objects.create(company=company, purchase_order=order, **item)
            services.recalc_purchase_order(order)
        except Exception as exc:
            return Response({"detail": str(exc)}, status=400)
        return Response(self.get_serializer(order).data, status=201)

    def perform_update(self, serializer):
        instance = self.get_object()
        if instance.status != "draft":
            raise serializers.ValidationError({"detail": "Only draft purchase orders can be edited."})
        serializer.save()

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        """Approve the purchase order."""
        order = services.approve_purchase_order(self.get_object(), request.user)
        return Response(self.get_serializer(order).data)

    @action(detail=True, methods=["post"])
    def receive(self, request, pk=None):
        """Receive all pending quantities and create a GRN."""
        try:
            grn = services.create_grn_from_po(self.get_object(), request.user, notes=request.data.get("notes", ""))
        except Exception as exc:
            return Response({"detail": str(exc)}, status=400)
        return Response(GRNSerializer(grn, context=self.get_serializer_context()).data, status=201)


class GRNItemSerializer(TenantModelSerializer):
    class Meta(TenantModelSerializer.Meta):
        model = GRNItem


class GRNSerializer(TenantModelSerializer):
    """Goods received note with items."""

    items = GRNItemSerializer(many=True, read_only=True)
    purchase_order_number = serializers.CharField(source="purchase_order.number", read_only=True)

    class Meta(TenantModelSerializer.Meta):
        model = GoodsReceivedNote
        read_only_fields = ("company", "created_by", "created_at", "updated_at", "number", "received_by", "journal_entry")


class GRNViewSet(ReadOnlyTenantViewSet):
    """Goods received notes (created through the purchase order receive action)."""

    model = GoodsReceivedNote
    serializer_class = GRNSerializer
    filterset_fields = ["purchase_order", "warehouse", "received_date"]
    search_fields = ["number", "purchase_order__number"]
    prefetch_related_fields = ("items",)


class VendorPaymentSerializer(TenantModelSerializer):
    """Vendor payment serializer."""

    supplier_name = serializers.CharField(source="supplier.name", read_only=True)
    purchase_order_number = serializers.CharField(source="purchase_order.number", read_only=True, default="")

    class Meta(TenantModelSerializer.Meta):
        model = VendorPayment
        read_only_fields = ("company", "created_by", "created_at", "updated_at", "number", "journal_entry")


class VendorPaymentViewSet(TenantViewSet):
    """Vendor payments: creation posts to the ledger."""

    model = VendorPayment
    serializer_class = VendorPaymentSerializer
    filterset_fields = ["method", "supplier", "purchase_order", "payment_date"]
    search_fields = ["number", "reference", "supplier__name"]

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        company = self.get_company()
        if company is None:
            return Response({"detail": "No company in scope."}, status=400)
        data = dict(serializer.validated_data)
        data.pop("company", None)
        data.pop("created_by", None)
        try:
            payment = VendorPayment.all_objects.create(company=company, created_by=request.user, **data)
            services.record_vendor_payment(payment, request.user)
        except Exception as exc:
            return Response({"detail": str(exc)}, status=400)
        return Response(self.get_serializer(payment).data, status=201)


class SupplierRatingSerializer(TenantModelSerializer):
    """Supplier rating serializer with computed score."""

    supplier_name = serializers.CharField(source="supplier.name", read_only=True)
    score = serializers.DecimalField(max_digits=4, decimal_places=2, read_only=True)

    class Meta(TenantModelSerializer.Meta):
        model = SupplierRating
        read_only_fields = ("company", "created_by", "created_at", "updated_at")


class SupplierRatingViewSet(TenantViewSet):
    """Supplier ratings; creation refreshes the supplier average rating."""

    model = SupplierRating
    serializer_class = SupplierRatingSerializer
    filterset_fields = ["supplier", "purchase_order"]

    def perform_create(self, serializer):
        company = self.get_company()
        if company is None:
            raise serializers.ValidationError({"detail": "No company in scope."})
        supplier = serializer.validated_data.get("supplier")
        if supplier is None or supplier.company_id != company.pk:
            raise serializers.ValidationError({"supplier": ["Supplier not found in the active company."]})
        rating = SupplierRating.all_objects.create(company=company, created_by=self.request.user, rated_by=self.request.user, **serializer.validated_data)
        services.rate_supplier(rating)
        serializer.instance = rating


router = DefaultRouter()
router.register("procurement/rfqs", RFQViewSet, basename="procurement-rfqs")
router.register("procurement/purchase-orders", PurchaseOrderViewSet, basename="procurement-purchase-orders")
router.register("procurement/grns", GRNViewSet, basename="procurement-grns")
router.register("procurement/vendor-payments", VendorPaymentViewSet, basename="procurement-vendor-payments")
router.register("procurement/supplier-ratings", SupplierRatingViewSet, basename="procurement-supplier-ratings")
