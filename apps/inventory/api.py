"""REST API for inventory: products, stock, moves, transfers, labels and low-stock alerts."""

from datetime import timedelta
from decimal import Decimal

from django.db.models import DecimalField, F, Sum
from django.db.models.functions import Coalesce
from django.http import HttpResponse
from django.urls import path
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError as DRFValidationError
from rest_framework.response import Response
from rest_framework.routers import DefaultRouter
from rest_framework.views import APIView

from apps.core.api import ReadOnlyTenantViewSet, TenantModelSerializer, TenantViewSet, resolve_company
from apps.core.exceptions import ERPError
from apps.core.utils import qr_code_data_uri
from apps.warehouse.models import Warehouse

from . import services
from .models import Product, ProductCategory, StockItem, StockMove, StockTransfer


class ProductLookupField(serializers.Field):
    """Accept a product id, SKU or barcode, limited to the request company."""

    default_error_messages = {"invalid": "No goods product in this company matches the value."}

    def to_internal_value(self, data):
        company = self.context.get("company")
        if company is None:
            raise serializers.ValidationError("No company in scope.")
        products = Product.all_objects.filter(company=company)
        product = None
        if isinstance(data, int) or (isinstance(data, str) and data.strip().isdigit()):
            product = products.filter(pk=int(data)).first()
        elif isinstance(data, str) and data.strip():
            raw = data.strip()
            product = (
                products.filter(sku__iexact=raw).first()
                or products.filter(barcode__iexact=raw).first()
            )
        if product is None:
            self.fail("invalid")
        return product

    def to_representation(self, value):
        return value.pk


class WarehouseLookupField(serializers.Field):
    """Accept a warehouse id, code or name, limited to the request company."""

    default_error_messages = {"invalid": "No warehouse in this company matches the value."}

    def to_internal_value(self, data):
        company = self.context.get("company")
        if company is None:
            raise serializers.ValidationError("No company in scope.")
        warehouses = Warehouse.all_objects.filter(company=company)
        warehouse = None
        if isinstance(data, int) or (isinstance(data, str) and data.strip().isdigit()):
            warehouse = warehouses.filter(pk=int(data)).first()
        elif isinstance(data, str) and data.strip():
            raw = data.strip()
            warehouse = (
                warehouses.filter(code__iexact=raw).first()
                or warehouses.filter(name__iexact=raw).first()
            )
        if warehouse is None:
            self.fail("invalid")
        return warehouse

    def to_representation(self, value):
        return value.pk


class ProductCategorySerializer(TenantModelSerializer):
    """Product category serializer."""

    class Meta(TenantModelSerializer.Meta):
        model = ProductCategory


class ProductSerializer(TenantModelSerializer):
    """Product serializer with live on-hand quantity."""

    category_name = serializers.CharField(source="category.name", read_only=True, default="")
    in_stock = serializers.DecimalField(max_digits=16, decimal_places=2, read_only=True)

    class Meta(TenantModelSerializer.Meta):
        model = Product


class ProductViewSet(TenantViewSet):
    """Products with label and QR helpers."""

    model = Product
    serializer_class = ProductSerializer
    filterset_fields = ["category", "product_type", "is_active", "track_batches"]
    search_fields = ["name", "sku", "barcode", "description"]
    ordering_fields = ["name", "sale_price", "cost_price", "created_at"]
    select_related_fields = ("category",)

    def get_queryset(self):
        return (
            super()
            .get_queryset()
            .annotate(
                _in_stock=Coalesce(
                    Sum("stock_items__quantity"),
                    Decimal("0.00"),
                    output_field=DecimalField(max_digits=18, decimal_places=2),
                )
            )
            .order_by("name")
        )

    @action(detail=True, methods=["get"])
    def label(self, request, pk=None):
        """Download a printable barcode + QR label PDF."""
        product = self.get_object()
        copies = request.query_params.get("copies", 1)
        pdf = services.product_label_pdf(product, copies)
        response = HttpResponse(pdf, content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="label-{product.sku}.pdf"'
        return response

    @action(detail=True, methods=["get"])
    def qr(self, request, pk=None):
        """Return the product QR code as a PNG data URI."""
        product = self.get_object()
        return Response({"sku": product.sku, "barcode": product.barcode, "qr_code": qr_code_data_uri(product.barcode or product.sku)})


class StockItemSerializer(TenantModelSerializer):
    """Stock level serializer with reserved, available and value amounts."""

    product_name = serializers.CharField(source="product.name", read_only=True)
    product_sku = serializers.CharField(source="product.sku", read_only=True)
    warehouse_name = serializers.CharField(source="warehouse.name", read_only=True)
    warehouse_code = serializers.CharField(source="warehouse.code", read_only=True)
    reserved_quantity = serializers.SerializerMethodField()
    available_quantity = serializers.SerializerMethodField()
    value = serializers.SerializerMethodField()

    class Meta(TenantModelSerializer.Meta):
        model = StockItem

    def _reserved(self, obj):
        mapping = self.context.get("reserved_map")
        if mapping is not None:
            return Decimal(mapping.get((obj.product_id, obj.warehouse_id), 0) or 0)
        return obj.reserved_quantity

    def get_reserved_quantity(self, obj):
        return f"{self._reserved(obj):.2f}"

    def get_available_quantity(self, obj):
        return f"{(obj.quantity - self._reserved(obj)):.2f}"

    def get_value(self, obj):
        return f"{(obj.quantity * obj.unit_cost):.2f}"


class AddStockSerializer(serializers.Serializer):
    """Add stock for one product in one warehouse."""

    product = ProductLookupField()
    warehouse = WarehouseLookupField()
    quantity = serializers.DecimalField(max_digits=16, decimal_places=2, min_value=Decimal("0.01"))
    unit_cost = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal("0"), required=False, allow_null=True)
    batch_number = serializers.CharField(max_length=60, required=False, allow_blank=True, default="")
    expiry_date = serializers.DateField(required=False, allow_null=True)
    reference = serializers.CharField(max_length=80, required=False, allow_blank=True, default="")
    notes = serializers.CharField(max_length=250, required=False, allow_blank=True, default="")


class SetStockLevelSerializer(AddStockSerializer):
    """Set the exact stock level for one product, warehouse and batch."""

    quantity = serializers.DecimalField(max_digits=16, decimal_places=2, min_value=Decimal("0"))


class AdjustStockSerializer(serializers.Serializer):
    """Increase or decrease stock with a reason."""

    ADJUSTMENT_TYPES = [("increase", "Increase stock"), ("decrease", "Decrease stock")]

    product = ProductLookupField()
    warehouse = WarehouseLookupField()
    adjustment_type = serializers.ChoiceField(choices=ADJUSTMENT_TYPES)
    quantity = serializers.DecimalField(max_digits=16, decimal_places=2, min_value=Decimal("0.01"))
    batch_number = serializers.CharField(max_length=60, required=False, allow_blank=True, default="")
    reason = serializers.CharField(max_length=200)
    reference = serializers.CharField(max_length=80, required=False, allow_blank=True, default="")
    notes = serializers.CharField(max_length=250, required=False, allow_blank=True, default="")


class StockTransferActionSerializer(serializers.Serializer):
    """One-step transfer between two warehouses."""

    product = ProductLookupField()
    from_warehouse = WarehouseLookupField()
    to_warehouse = WarehouseLookupField()
    quantity = serializers.DecimalField(max_digits=16, decimal_places=2, min_value=Decimal("0.01"))
    batch_number = serializers.CharField(max_length=60, required=False, allow_blank=True, default="")
    reference = serializers.CharField(max_length=80, required=False, allow_blank=True, default="")
    notes = serializers.CharField(max_length=250, required=False, allow_blank=True, default="")


class StockItemViewSet(ReadOnlyTenantViewSet):
    """Current stock levels per product/warehouse/batch, with stock entry actions."""

    model = StockItem
    serializer_class = StockItemSerializer
    filterset_fields = ["product", "warehouse", "batch_number"]
    search_fields = ["product__name", "product__sku", "product__barcode", "batch_number"]
    ordering_fields = ["quantity", "expiry_date"]
    select_related_fields = ("product", "warehouse")
    action_permissions = {
        "add": "inventory.update",
        "set_level": "inventory.update",
        "adjust": "inventory.update",
        "transfer": "inventory.update",
    }

    def get_queryset(self):
        qs = super().get_queryset()
        params = self.request.query_params
        if params.get("low") in {"1", "true", "yes", "on"}:
            qs = qs.filter(product__reorder_level__gt=0, quantity__lte=F("product__reorder_level"))
        if params.get("category") and str(params.get("category")).isdigit():
            qs = qs.filter(product__category_id=int(params.get("category")))
        expiry = (params.get("expiry") or "").lower()
        today = timezone.localdate()
        if expiry == "expired":
            qs = qs.filter(expiry_date__lt=today)
        elif expiry == "soon":
            qs = qs.filter(expiry_date__gte=today, expiry_date__lte=today + timedelta(days=30))
        return qs

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["reserved_map"] = services.reserved_stock_map(resolve_company(self.request))
        return context

    def _run(self, serializer, service, *, status_code=status.HTTP_201_CREATED):
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            result = service(data, self.request)
        except ERPError as exc:
            raise DRFValidationError({"detail": str(exc)}) from exc
        return Response(result, status=status_code)

    @action(detail=False, methods=["post"], url_path="add")
    def add(self, request):
        """Add stock and record a receipt movement."""
        def service(data, req):
            move = services.add_stock_entry(
                data["product"],
                data["warehouse"],
                data["quantity"],
                unit_cost=data.get("unit_cost"),
                batch_number=data.get("batch_number", ""),
                expiry_date=data.get("expiry_date"),
                reference=data.get("reference", ""),
                notes=data.get("notes", ""),
                user=req.user,
            )
            return StockMoveSerializer(move, context=self.get_serializer_context()).data

        return self._run(AddStockSerializer(data=request.data, context=self.get_serializer_context()), service)

    @action(detail=False, methods=["post"], url_path="set-level")
    def set_level(self, request):
        """Set the exact stock level. The signed difference becomes an adjustment."""
        def service(data, req):
            move = services.set_stock_level_entry(
                data["product"],
                data["warehouse"],
                data["quantity"],
                unit_cost=data.get("unit_cost"),
                batch_number=data.get("batch_number", ""),
                expiry_date=data.get("expiry_date"),
                reference=data.get("reference", ""),
                notes=data.get("notes", ""),
                user=req.user,
            )
            context = self.get_serializer_context()
            if move is None:
                return {
                    "changed": False,
                    "detail": "The stock level is already at the target quantity. No adjustment was recorded.",
                    "move": None,
                }
            return {"changed": True, "move": StockMoveSerializer(move, context=context).data}

        return self._run(SetStockLevelSerializer(data=request.data, context=self.get_serializer_context()), service, status_code=status.HTTP_200_OK)

    @action(detail=False, methods=["post"], url_path="adjust")
    def adjust(self, request):
        """Increase or decrease stock and record an adjustment movement."""
        def service(data, req):
            move = services.adjust_stock_entry(
                data["product"],
                data["warehouse"],
                data["adjustment_type"],
                data["quantity"],
                batch_number=data.get("batch_number", ""),
                reference=data.get("reference", ""),
                reason=data["reason"],
                notes=data.get("notes", ""),
                user=req.user,
            )
            return StockMoveSerializer(move, context=self.get_serializer_context()).data

        return self._run(AdjustStockSerializer(data=request.data, context=self.get_serializer_context()), service)

    @action(detail=False, methods=["post"], url_path="transfer")
    def transfer(self, request):
        """Transfer stock between two warehouses in one transaction."""
        def service(data, req):
            transfer = services.transfer_stock_entry(
                data["product"],
                data["from_warehouse"],
                data["to_warehouse"],
                data["quantity"],
                batch_number=data.get("batch_number", ""),
                reference=data.get("reference", ""),
                notes=data.get("notes", ""),
                user=req.user,
            )
            return StockTransferSerializer(transfer, context=self.get_serializer_context()).data

        return self._run(StockTransferActionSerializer(data=request.data, context=self.get_serializer_context()), service)


class StockMoveSerializer(TenantModelSerializer):
    """Stock movement serializer."""

    product_name = serializers.CharField(source="product.name", read_only=True)
    warehouse_name = serializers.CharField(source="warehouse.name", read_only=True)

    class Meta(TenantModelSerializer.Meta):
        model = StockMove
        fields = (
            "id", "product", "product_name", "warehouse", "warehouse_name", "destination_warehouse",
            "move_type", "quantity", "quantity_before", "quantity_after", "quantity_change",
            "unit_cost", "reference", "reason", "batch_number", "expiry_date",
            "notes", "moved_at", "company", "created_by", "created_at", "updated_at",
        )
        read_only_fields = fields


class StockMoveViewSet(ReadOnlyTenantViewSet):
    """Immutable stock movement history."""

    model = StockMove
    serializer_class = StockMoveSerializer
    filterset_fields = ["product", "warehouse", "move_type", "reference"]
    search_fields = ["reference", "product__name", "product__sku", "reason", "notes"]
    ordering_fields = ["moved_at", "quantity"]
    select_related_fields = ("product", "warehouse")


class StockTransferSerializer(TenantModelSerializer):
    """Stock transfer serializer."""

    class Meta(TenantModelSerializer.Meta):
        model = StockTransfer
        read_only_fields = (
            "company", "created_by", "created_at", "updated_at", "number", "status",
            "dispatched_at", "unit_cost", "completed_at",
        )

    def validate(self, attrs):
        instance = getattr(self, "instance", None)
        product = attrs.get("product") or getattr(instance, "product", None)
        from_wh = attrs.get("from_warehouse") or getattr(instance, "from_warehouse", None)
        to_wh = attrs.get("to_warehouse") or getattr(instance, "to_warehouse", None)
        company = self.context.get("company")
        batch = attrs.get("batch_number", getattr(instance, "batch_number", ""))
        if from_wh and to_wh and from_wh.pk == to_wh.pk:
            raise serializers.ValidationError({"to_warehouse": "Source and destination warehouses must differ."})
        quantity = attrs.get("quantity", getattr(instance, "quantity", None))
        if quantity is not None and quantity <= 0:
            raise serializers.ValidationError({"quantity": "Quantity must be greater than zero."})
        if company is not None:
            if product is not None and product.company_id != company.pk:
                raise serializers.ValidationError({"product": "Choose a product in this company."})
            if from_wh is not None and from_wh.company_id != company.pk:
                raise serializers.ValidationError({"from_warehouse": "Choose a warehouse in this company."})
            if to_wh is not None and to_wh.company_id != company.pk:
                raise serializers.ValidationError({"to_warehouse": "Choose a warehouse in this company."})
        if product is not None:
            if product.product_type == "service":
                raise serializers.ValidationError({"product": "Service products do not hold physical stock."})
            if product.track_batches and not (batch or "").strip():
                raise serializers.ValidationError({"batch_number": "Batch number is required because this product tracks batches."})
        return attrs


class StockTransferViewSet(TenantViewSet):
    """Inter-warehouse transfers with a complete action."""

    model = StockTransfer
    serializer_class = StockTransferSerializer
    filterset_fields = ["status", "from_warehouse", "to_warehouse", "product"]
    search_fields = ["number", "product__name", "notes"]
    ordering_fields = ["created_at"]

    @action(detail=True, methods=["post"])
    def complete(self, request, pk=None):
        """Execute the draft transfer in one step (dispatch, then receive)."""
        transfer = services.complete_stock_transfer(self.get_object(), request.user)
        return Response(self.get_serializer(transfer).data)

    @action(detail=True, methods=["post"])
    def dispatch(self, request, pk=None):
        """Dispatch the draft transfer. Stock leaves the source and is in transit."""
        transfer = services.dispatch_stock_transfer(self.get_object(), request.user, reason=request.data.get("reason", "") if hasattr(request, "data") else "")
        return Response(self.get_serializer(transfer).data)

    @action(detail=True, methods=["post"])
    def receive(self, request, pk=None):
        """Receive an in-transit transfer into the destination warehouse."""
        transfer = services.receive_stock_transfer(self.get_object(), request.user, reason=request.data.get("reason", "") if hasattr(request, "data") else "")
        return Response(self.get_serializer(transfer).data)


class LowStockAPIView(APIView):
    """Products at or below reorder level."""

    def get(self, request):
        company = resolve_company(request)
        if company is None:
            return Response({"detail": "No company in scope."}, status=400)
        return Response({"results": services.low_stock_items(company)})


class StockValuationAPIView(APIView):
    """Inventory valuation summary."""

    def get(self, request):
        company = resolve_company(request)
        if company is None:
            return Response({"detail": "No company in scope."}, status=400)
        valuation = services.stock_valuation(company)
        return Response({"total_value": valuation["total_value"], "rows": valuation["rows"]})


class ProductCategoryViewSet(TenantViewSet):
    """Product categories."""

    model = ProductCategory
    serializer_class = ProductCategorySerializer
    search_fields = ["name"]
    ordering_fields = ["name"]


router = DefaultRouter()
router.register("inventory/categories", ProductCategoryViewSet, basename="inventory-categories")
router.register("inventory/products", ProductViewSet, basename="inventory-products")
router.register("inventory/stock", StockItemViewSet, basename="inventory-stock")
router.register("inventory/moves", StockMoveViewSet, basename="inventory-moves")
router.register("inventory/transfers", StockTransferViewSet, basename="inventory-transfers")

urlpatterns = [
    path("inventory/low-stock/", LowStockAPIView.as_view(), name="api_inventory_low_stock"),
    path("inventory/valuation/", StockValuationAPIView.as_view(), name="api_inventory_valuation"),
]
