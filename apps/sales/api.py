"""REST API for sales: quotations, orders, invoices, credit notes and payments."""

from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.routers import DefaultRouter

from apps.core.api import TenantModelSerializer, TenantViewSet
from apps.inventory.models import Product

from . import services
from .models import (
    CreditNote, CreditNoteItem, CustomerPayment, Quotation, QuotationItem,
    SalesInvoice, SalesInvoiceItem, SalesOrder, SalesOrderItem,
)

AUTO_FIELDS = {"number", "status", "subtotal", "tax_amount", "total", "amount_paid", "journal_entry", "line_total"}


def _company_products(company):
    return Product.all_objects.filter(company=company) if company is not None else Product.all_objects.none()


class LineInputSerializer(serializers.Serializer):
    """Input serializer for one document line."""

    product = serializers.PrimaryKeyRelatedField(queryset=Product.all_objects.all(), required=False, allow_null=True)
    description = serializers.CharField(required=False, allow_blank=True, default="")
    quantity = serializers.DecimalField(max_digits=14, decimal_places=2, required=False, default=1)
    unit_price = serializers.DecimalField(max_digits=14, decimal_places=2, required=False, default=0)
    discount_percent = serializers.DecimalField(max_digits=5, decimal_places=2, required=False, default=0)
    tax_rate = serializers.DecimalField(max_digits=5, decimal_places=2, required=False, default=0)


class QuotationItemSerializer(TenantModelSerializer):
    class Meta(TenantModelSerializer.Meta):
        model = QuotationItem
        read_only_fields = ("company", "created_by", "created_at", "updated_at", "line_total")


class SalesOrderItemSerializer(TenantModelSerializer):
    class Meta(TenantModelSerializer.Meta):
        model = SalesOrderItem
        read_only_fields = ("company", "created_by", "created_at", "updated_at", "line_total")


class SalesInvoiceItemSerializer(TenantModelSerializer):
    product_name = serializers.CharField(source="product.name", read_only=True, default="")

    class Meta(TenantModelSerializer.Meta):
        model = SalesInvoiceItem
        read_only_fields = ("company", "created_by", "created_at", "updated_at", "line_total")


class CreditNoteItemSerializer(TenantModelSerializer):
    class Meta(TenantModelSerializer.Meta):
        model = CreditNoteItem
        read_only_fields = ("company", "created_by", "created_at", "updated_at", "line_total")


class QuotationSerializer(TenantModelSerializer):
    """Quotation with items; accepts input_items on create."""

    items = QuotationItemSerializer(many=True, read_only=True)
    input_items = LineInputSerializer(many=True, write_only=True, required=False)
    customer_name = serializers.CharField(source="customer.name", read_only=True)

    class Meta(TenantModelSerializer.Meta):
        model = Quotation
        read_only_fields = ("company", "created_by", "created_at", "updated_at", "number", "status", "subtotal", "tax_amount", "total")


class SalesOrderSerializer(TenantModelSerializer):
    """Sales order with items; accepts input_items on create."""

    items = SalesOrderItemSerializer(many=True, read_only=True)
    input_items = LineInputSerializer(many=True, write_only=True, required=False)
    customer_name = serializers.CharField(source="customer.name", read_only=True)

    class Meta(TenantModelSerializer.Meta):
        model = SalesOrder
        read_only_fields = ("company", "created_by", "created_at", "updated_at", "number", "status", "subtotal", "tax_amount", "total")


class SalesInvoiceSerializer(TenantModelSerializer):
    """Sales invoice with items; accepts input_items on create."""

    items = SalesInvoiceItemSerializer(many=True, read_only=True)
    input_items = LineInputSerializer(many=True, write_only=True, required=False)
    customer_name = serializers.CharField(read_only=True)
    balance_due = serializers.DecimalField(max_digits=16, decimal_places=2, read_only=True)

    class Meta(TenantModelSerializer.Meta):
        model = SalesInvoice
        read_only_fields = ("company", "created_by", "created_at", "updated_at", "number", "status", "subtotal", "tax_amount", "total", "amount_paid", "journal_entry")


class CreditNoteSerializer(TenantModelSerializer):
    """Credit note with items; accepts input_items on create."""

    items = CreditNoteItemSerializer(many=True, read_only=True)
    input_items = LineInputSerializer(many=True, write_only=True, required=False)

    class Meta(TenantModelSerializer.Meta):
        model = CreditNote
        read_only_fields = ("company", "created_by", "created_at", "updated_at", "number", "status", "subtotal", "tax_amount", "total", "journal_entry")


class CustomerPaymentSerializer(TenantModelSerializer):
    """Customer payment."""

    invoice_number = serializers.CharField(source="invoice.number", read_only=True, default="")
    customer_name = serializers.CharField(source="customer.name", read_only=True, default="")

    class Meta(TenantModelSerializer.Meta):
        model = CustomerPayment
        read_only_fields = ("company", "created_by", "created_at", "updated_at", "number", "journal_entry")


class DocumentCreateMixin:
    """Create a header + nested line items and recalculate totals."""

    item_model = None
    recalc = None

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        items = data.pop("input_items", None) or []
        company = self.get_company()
        if company is None:
            return Response({"detail": "No company in scope."}, status=400)
        model = self.model
        create_kwargs = {}
        for key, value in data.items():
            if key not in AUTO_FIELDS and hasattr(model, key):
                create_kwargs[key] = value
        for item in items:
            product = item.get("product")
            if product is not None and product.company_id != company.pk:
                return Response({"input_items": ["A product belongs to a different company."]}, status=400)
            if not item.get("description") and product is not None:
                item["description"] = product.name
        try:
            document = model.all_objects.create(company=company, created_by=request.user, **create_kwargs)
            for item in items:
                self.item_model.all_objects.create(company=company, created_by=request.user, **{self.fk_name: document}, **item)
            if self.recalc is not None:
                self.recalc(document)
        except Exception as exc:
            return Response({"detail": str(exc)}, status=400)
        return Response(self.get_serializer(document).data, status=201)


class QuotationViewSet(DocumentCreateMixin, TenantViewSet):
    """Quotations with convert action."""

    model = Quotation
    serializer_class = QuotationSerializer
    item_model = QuotationItem
    fk_name = "quotation"
    recalc = staticmethod(services.recalc_quotation)
    filterset_fields = ["status", "customer", "date"]
    search_fields = ["number", "customer__name", "notes"]
    ordering_fields = ["date", "total"]
    prefetch_related_fields = ("items",)
    action_permissions = {"convert": "sales.update"}

    @action(detail=True, methods=["post"])
    def convert(self, request, pk=None):
        """Create a draft sales order from this quotation."""
        order = services.convert_quotation(self.get_object(), request.user)
        return Response(SalesOrderSerializer(order, context=self.get_serializer_context()).data, status=201)


class SalesOrderViewSet(DocumentCreateMixin, TenantViewSet):
    """Sales orders with confirm and invoice actions."""

    model = SalesOrder
    serializer_class = SalesOrderSerializer
    item_model = SalesOrderItem
    fk_name = "order"
    recalc = staticmethod(services.recalc_sales_order)
    filterset_fields = ["status", "customer", "warehouse", "order_date"]
    search_fields = ["number", "customer__name", "notes"]
    ordering_fields = ["order_date", "total"]
    prefetch_related_fields = ("items",)
    action_permissions = {"confirm": "sales.update", "invoice": "sales.create"}

    @action(detail=True, methods=["post"])
    def confirm(self, request, pk=None):
        """Confirm the order."""
        order = services.confirm_sales_order(self.get_object(), request.user)
        return Response(self.get_serializer(order).data)

    @action(detail=True, methods=["post"])
    def invoice(self, request, pk=None):
        """Create a draft invoice from the confirmed order."""
        invoice = services.create_invoice_from_order(self.get_object(), request.user)
        return Response(SalesInvoiceSerializer(invoice, context=self.get_serializer_context()).data, status=201)


class SalesInvoiceViewSet(DocumentCreateMixin, TenantViewSet):
    """Sales invoices with post action."""

    model = SalesInvoice
    serializer_class = SalesInvoiceSerializer
    item_model = SalesInvoiceItem
    fk_name = "invoice"
    recalc = staticmethod(services.recalc_sales_invoice)
    filterset_fields = ["status", "customer", "warehouse", "invoice_date"]
    search_fields = ["number", "customer__name", "notes"]
    ordering_fields = ["invoice_date", "total", "created_at"]
    prefetch_related_fields = ("items",)
    action_permissions = {"post": "sales.update"}

    @action(detail=True, methods=["post"])
    def post(self, request, pk=None):
        """Post the invoice (revenue journal + stock issue)."""
        invoice = services.post_sales_invoice(self.get_object(), request.user)
        return Response(self.get_serializer(invoice).data)


class CreditNoteViewSet(DocumentCreateMixin, TenantViewSet):
    """Credit notes with post action."""

    model = CreditNote
    serializer_class = CreditNoteSerializer
    item_model = CreditNoteItem
    fk_name = "credit_note"
    recalc = staticmethod(services.recalc_credit_note)
    filterset_fields = ["status", "invoice"]
    search_fields = ["number", "reason", "invoice__number"]
    ordering_fields = ["date", "total"]
    prefetch_related_fields = ("items",)
    action_permissions = {"post": "sales.update"}

    @action(detail=True, methods=["post"])
    def post(self, request, pk=None):
        """Post the credit note (reversal journal + optional restock)."""
        note = services.post_credit_note(self.get_object(), request.user)
        return Response(self.get_serializer(note).data)


class CustomerPaymentViewSet(TenantViewSet):
    """Customer payments; creation posts to the ledger and updates the invoice."""

    model = CustomerPayment
    serializer_class = CustomerPaymentSerializer
    filterset_fields = ["method", "customer", "invoice", "payment_date"]
    search_fields = ["number", "reference", "customer__name"]
    ordering_fields = ["payment_date", "amount"]
    action_permissions = {"create": "sales.update"}

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        company = self.get_company()
        if company is None:
            return Response({"detail": "No company in scope."}, status=400)
        data = serializer.validated_data
        try:
            payment = CustomerPayment.all_objects.create(company=company, created_by=request.user, **data)
            services.record_customer_payment(payment, request.user)
        except Exception as exc:
            return Response({"detail": str(exc)}, status=400)
        return Response(self.get_serializer(payment).data, status=201)


router = DefaultRouter()
router.register("sales/quotations", QuotationViewSet, basename="sales-quotations")
router.register("sales/orders", SalesOrderViewSet, basename="sales-orders")
router.register("sales/invoices", SalesInvoiceViewSet, basename="sales-invoices")
router.register("sales/credit-notes", CreditNoteViewSet, basename="sales-credit-notes")
router.register("sales/payments", CustomerPaymentViewSet, basename="sales-payments")
