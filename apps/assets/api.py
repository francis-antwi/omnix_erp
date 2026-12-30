"""REST API for assets."""

from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.routers import DefaultRouter

from apps.core.api import ReadOnlyTenantViewSet, TenantModelSerializer, TenantViewSet

from . import services
from .models import Asset, AssetAssignment, AssetCategory, AssetHistory, AssetMaintenance


class AssetCategorySerializer(TenantModelSerializer):
    class Meta(TenantModelSerializer.Meta):
        model = AssetCategory


class AssetSerializer(TenantModelSerializer):
    """Asset serializer with warranty state."""

    warranty_active = serializers.BooleanField(read_only=True)
    category_name = serializers.CharField(source="category.name", read_only=True, default="")

    class Meta(TenantModelSerializer.Meta):
        model = Asset
        read_only_fields = ("company", "created_by", "created_at", "updated_at", "code", "current_value", "assigned_to")


class AssetViewSet(TenantViewSet):
    """Assets with assign, return and depreciate actions."""

    model = Asset
    serializer_class = AssetSerializer
    filterset_fields = ["status", "category", "assigned_to", "location"]
    search_fields = ["name", "code", "serial_number", "location"]
    ordering_fields = ["name", "purchase_date", "purchase_cost"]
    action_permissions = {"assign": "assets.update", "depreciate": "assets.update", "return_asset": "assets.update"}

    @action(detail=True, methods=["post"])
    def assign(self, request, pk=None):
        """Assign the asset to an employee."""
        from apps.hr.models import Employee

        employee = Employee.objects.filter(pk=request.data.get("employee")).first()
        if employee is None:
            return Response({"employee": ["Employee not found in the active company."]}, status=400)
        try:
            assignment = services.assign_asset(self.get_object(), employee, notes=request.data.get("notes", ""), user=request.user)
        except Exception as exc:
            return Response({"detail": str(exc)}, status=400)
        return Response(AssetAssignmentSerializer(assignment, context=self.get_serializer_context()).data, status=201)

    @action(detail=True, methods=["post"], url_path="return")
    def return_asset(self, request, pk=None):
        """Return the asset from its current assignment."""
        asset = self.get_object()
        assignment = asset.assignments.filter(returned_date__isnull=True).first()
        if assignment is None:
            return Response({"detail": "This asset has no open assignment."}, status=400)
        try:
            assignment = services.return_asset(assignment, request.data.get("condition", ""), request.user)
        except Exception as exc:
            return Response({"detail": str(exc)}, status=400)
        return Response(AssetAssignmentSerializer(assignment, context=self.get_serializer_context()).data)

    @action(detail=True, methods=["post"])
    def depreciate(self, request, pk=None):
        """Post one year of straight-line depreciation."""
        try:
            amount = services.run_depreciation(self.get_object(), user=request.user)
        except Exception as exc:
            return Response({"detail": str(exc)}, status=400)
        return Response({"detail": f"Depreciation {amount} posted.", "amount": amount})


class AssetAssignmentSerializer(TenantModelSerializer):
    """Asset assignment serializer with return action."""

    employee_name = serializers.CharField(source="employee.full_name", read_only=True)
    asset_name = serializers.CharField(source="asset.name", read_only=True)

    class Meta(TenantModelSerializer.Meta):
        model = AssetAssignment
        read_only_fields = ("company", "created_by", "created_at", "updated_at", "returned_date", "condition_on_return")


class AssetAssignmentViewSet(TenantViewSet):
    """Asset assignments."""

    model = AssetAssignment
    serializer_class = AssetAssignmentSerializer
    filterset_fields = ["asset", "employee"]
    select_related_fields = ("asset", "employee")
    action_permissions = {"return_asset": "assets.update"}

    def perform_create(self, serializer):
        company = self.get_company()
        asset = serializer.validated_data.get("asset")
        employee = serializer.validated_data.get("employee")
        if company is None or asset is None or asset.company_id != company.pk or employee is None or employee.company_id != company.pk:
            raise serializers.ValidationError({"detail": "Asset and employee must belong to the active company."})
        try:
            assignment = services.assign_asset(asset, employee, notes=serializer.validated_data.get("notes", ""), user=self.request.user)
        except Exception as exc:
            raise serializers.ValidationError({"detail": str(exc)})
        serializer.instance = assignment

    @action(detail=True, methods=["post"], url_path="return")
    def return_asset(self, request, pk=None):
        """Return the asset."""
        try:
            assignment = services.return_asset(self.get_object(), request.data.get("condition", ""), request.user)
        except Exception as exc:
            return Response({"detail": str(exc)}, status=400)
        return Response(self.get_serializer(assignment).data)


class AssetMaintenanceSerializer(TenantModelSerializer):
    """Maintenance serializer with complete action."""

    asset_name = serializers.CharField(source="asset.name", read_only=True)

    class Meta(TenantModelSerializer.Meta):
        model = AssetMaintenance
        read_only_fields = ("company", "created_by", "created_at", "updated_at", "journal_entry")


class AssetMaintenanceViewSet(TenantViewSet):
    """Asset maintenance jobs."""

    model = AssetMaintenance
    serializer_class = AssetMaintenanceSerializer
    filterset_fields = ["status", "asset"]
    search_fields = ["description", "vendor", "asset__name"]
    action_permissions = {"complete": "assets.update"}

    @action(detail=True, methods=["post"])
    def complete(self, request, pk=None):
        """Complete the maintenance job and book its cost."""
        try:
            maintenance = services.complete_maintenance(self.get_object(), request.user)
        except Exception as exc:
            return Response({"detail": str(exc)}, status=400)
        return Response(self.get_serializer(maintenance).data)


class AssetHistorySerializer(TenantModelSerializer):
    class Meta(TenantModelSerializer.Meta):
        model = AssetHistory
        fields = ("id", "asset", "action", "description", "performed_by", "performed_at")


class AssetHistoryViewSet(ReadOnlyTenantViewSet):
    model = AssetHistory
    serializer_class = AssetHistorySerializer
    filterset_fields = ["asset", "action"]


class AssetCategoryViewSet(TenantViewSet):
    """Asset categories."""

    model = AssetCategory
    serializer_class = AssetCategorySerializer
    search_fields = ["name"]


router = DefaultRouter()
router.register("assets/categories", AssetCategoryViewSet, basename="assets-categories")
router.register("assets/assets", AssetViewSet, basename="assets-assets")
router.register("assets/assignments", AssetAssignmentViewSet, basename="assets-assignments")
router.register("assets/maintenance", AssetMaintenanceViewSet, basename="assets-maintenance")
router.register("assets/history", AssetHistoryViewSet, basename="assets-history")
