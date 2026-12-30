"""REST API for POS sessions and orders."""

from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.routers import DefaultRouter

from apps.core.api import ReadOnlyTenantViewSet, TenantModelSerializer, TenantViewSet

from . import services
from .models import PosOrder, PosOrderItem, PosSession


class PosSessionSerializer(TenantModelSerializer):
    """POS session serializer."""

    cashier_name = serializers.CharField(source="cashier.get_full_name", read_only=True, default="")

    class Meta(TenantModelSerializer.Meta):
        model = PosSession
        read_only_fields = ("company", "created_by", "created_at", "updated_at", "number", "expected_cash", "status", "opened_at", "closed_at", "cashier")


class PosSessionViewSet(TenantViewSet):
    """POS sessions with close and checkout actions."""

    model = PosSession
    serializer_class = PosSessionSerializer
    filterset_fields = ["status", "warehouse", "cashier"]
    search_fields = ["number"]
    action_permissions = {"close": "pos.update", "checkout": "pos.create"}

    def perform_create(self, serializer):
        company = self.get_company()
        if company is None:
            raise serializers.ValidationError({"detail": "No company in scope."})
        warehouse = serializer.validated_data.get("warehouse")
        session = services.open_session(
            company,
            warehouse,
            cashier=self.request.user,
            opening_float=serializer.validated_data.get("opening_float", 0),
            notes=serializer.validated_data.get("notes", ""),
        )
        serializer.instance = session

    @action(detail=True, methods=["post"])
    def close(self, request, pk=None):
        """Close the session with the counted cash amount."""
        if request.data.get("closing_cash") is None:
            return Response({"closing_cash": ["This field is required."]}, status=400)
        try:
            session = services.close_session(self.get_object(), request.data.get("closing_cash"), request.user)
        except Exception as exc:
            return Response({"detail": str(exc)}, status=400)
        return Response(self.get_serializer(session).data)

    @action(detail=True, methods=["post"])
    def checkout(self, request, pk=None):
        """Complete a sale in this session."""
        try:
            order = services.checkout(
                self.get_object(),
                items=request.data.get("items") or [],
                payment_method=request.data.get("payment_method", "cash"),
                amount_tendered=request.data.get("amount_tendered"),
                customer=self._resolve_customer(request.data.get("customer")),
                user=request.user,
            )
        except Exception as exc:
            return Response({"detail": str(exc)}, status=400)
        return Response(PosOrderSerializer(order, context=self.get_serializer_context()).data, status=201)

    def _resolve_customer(self, customer_id):
        if not customer_id:
            return None
        from apps.customers.models import Customer

        company = self.get_company()
        return Customer.all_objects.filter(pk=customer_id, company=company).first()


class PosOrderItemSerializer(TenantModelSerializer):
    class Meta(TenantModelSerializer.Meta):
        model = PosOrderItem


class PosOrderSerializer(TenantModelSerializer):
    """POS order with items."""

    items = PosOrderItemSerializer(many=True, read_only=True)
    invoice_number = serializers.CharField(source="invoice.number", read_only=True, default="")
    session_number = serializers.CharField(source="session.number", read_only=True, default="")

    class Meta(TenantModelSerializer.Meta):
        model = PosOrder
        read_only_fields = ("company", "created_by", "created_at", "updated_at", "number", "invoice", "subtotal", "tax_amount", "total", "change_amount", "status")


class PosOrderViewSet(ReadOnlyTenantViewSet):
    """Completed POS orders."""

    model = PosOrder
    serializer_class = PosOrderSerializer
    filterset_fields = ["session", "payment_method", "status", "customer"]
    search_fields = ["number", "invoice__number"]
    ordering_fields = ["created_at", "total"]
    prefetch_related_fields = ("items",)


router = DefaultRouter()
router.register("pos/sessions", PosSessionViewSet, basename="pos-sessions")
router.register("pos/orders", PosOrderViewSet, basename="pos-orders")
