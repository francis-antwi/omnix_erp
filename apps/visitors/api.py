"""REST API for visitors and visits."""

from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.routers import DefaultRouter

from apps.core.api import TenantModelSerializer, TenantViewSet

from . import services
from .models import Visit, Visitor


class VisitorSerializer(TenantModelSerializer):
    class Meta(TenantModelSerializer.Meta):
        model = Visitor


class VisitSerializer(TenantModelSerializer):
    """Visit serializer."""

    visitor_name = serializers.CharField(source="visitor.full_name", read_only=True)
    host_name = serializers.CharField(source="host.get_full_name", read_only=True, default="")

    class Meta(TenantModelSerializer.Meta):
        model = Visit
        read_only_fields = ("company", "created_by", "created_at", "updated_at", "pass_code", "check_in", "check_out", "status", "host_notified")


class VisitorViewSet(TenantViewSet):
    """Visitors."""

    model = Visitor
    serializer_class = VisitorSerializer
    search_fields = ["full_name", "email", "phone", "company_name", "id_number"]
    ordering_fields = ["full_name", "created_at"]


class VisitViewSet(TenantViewSet):
    """Visits with check-in, check-out and QR pass actions."""

    model = Visit
    serializer_class = VisitSerializer
    filterset_fields = ["status", "visitor", "host"]
    search_fields = ["visitor__full_name", "purpose"]
    ordering_fields = ["scheduled_start"]
    select_related_fields = ("visitor", "host")
    action_permissions = {"check_in": "visitors.update", "check_out": "visitors.update"}

    def perform_create(self, serializer):
        company = self.get_company()
        if company is None:
            raise serializers.ValidationError({"detail": "No company in scope."})
        data = serializer.validated_data
        visitor = data.get("visitor")
        if visitor is None or visitor.company_id != company.pk:
            raise serializers.ValidationError({"visitor": ["Visitor not found in the active company."]})
        host = data.get("host") or (self.request.user if self.request.user.company_id == company.pk else None)
        if host is not None and host.company_id != company.pk:
            raise serializers.ValidationError({"host": ["Host must belong to the active company."]})
        visit = services.register_visit(
            company,
            visitor,
            purpose=data.get("purpose", ""),
            host=host,
            scheduled_start=data.get("scheduled_start"),
            scheduled_end=data.get("scheduled_end"),
            user=self.request.user,
            notes=data.get("notes", ""),
        )
        serializer.instance = visit

    @action(detail=True, methods=["post"], url_path="check-in")
    def check_in(self, request, pk=None):
        """Check the visitor in."""
        try:
            visit = services.check_in_visit(self.get_object(), request.user)
        except Exception as exc:
            return Response({"detail": str(exc)}, status=400)
        return Response(self.get_serializer(visit).data)

    @action(detail=True, methods=["post"], url_path="check-out")
    def check_out(self, request, pk=None):
        """Check the visitor out."""
        try:
            visit = services.check_out_visit(self.get_object(), request.user)
        except Exception as exc:
            return Response({"detail": str(exc)}, status=400)
        return Response(self.get_serializer(visit).data)

    @action(detail=True, methods=["get"])
    def qr(self, request, pk=None):
        """Return the QR pass data URI and pass URL."""
        visit = self.get_object()
        return Response({"pass_code": str(visit.pass_code), "pass_url": visit.pass_url, "qr_code": services.visit_qr_data_uri(visit)})


router = DefaultRouter()
router.register("visitors/visitors", VisitorViewSet, basename="visitors-visitors")
router.register("visitors/visits", VisitViewSet, basename="visitors-visits")
