"""REST API for fleet."""

from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.routers import DefaultRouter
from rest_framework.views import APIView

from apps.core.api import TenantModelSerializer, TenantViewSet, resolve_company

from . import services
from .models import Driver, FuelLog, Trip, Vehicle, VehicleMaintenance


class VehicleSerializer(TenantModelSerializer):
    class Meta(TenantModelSerializer.Meta):
        model = Vehicle


class DriverSerializer(TenantModelSerializer):
    class Meta(TenantModelSerializer.Meta):
        model = Driver


class FuelLogSerializer(TenantModelSerializer):
    class Meta(TenantModelSerializer.Meta):
        model = FuelLog
        read_only_fields = ("company", "created_by", "created_at", "updated_at", "total_cost")


class VehicleMaintenanceSerializer(TenantModelSerializer):
    class Meta(TenantModelSerializer.Meta):
        model = VehicleMaintenance


class TripSerializer(TenantModelSerializer):
    """Trip serializer with complete action."""

    class Meta(TenantModelSerializer.Meta):
        model = Trip
        read_only_fields = ("company", "created_by", "created_at", "updated_at", "distance", "end_time")


class VehicleViewSet(TenantViewSet):
    model = Vehicle
    serializer_class = VehicleSerializer
    filterset_fields = ["status", "vehicle_type", "ownership"]
    search_fields = ["name", "plate_number", "make", "model_name"]


class DriverViewSet(TenantViewSet):
    model = Driver
    serializer_class = DriverSerializer
    filterset_fields = ["is_active"]
    search_fields = ["name", "license_number", "phone", "email"]


class FuelLogViewSet(TenantViewSet):
    model = FuelLog
    serializer_class = FuelLogSerializer
    filterset_fields = ["vehicle", "driver", "date"]
    search_fields = ["station", "vehicle__plate_number"]
    ordering_fields = ["date", "total_cost"]


class VehicleMaintenanceViewSet(TenantViewSet):
    model = VehicleMaintenance
    serializer_class = VehicleMaintenanceSerializer
    filterset_fields = ["vehicle", "status", "maintenance_type"]
    search_fields = ["description", "vendor", "vehicle__plate_number"]


class TripViewSet(TenantViewSet):
    """Trips with complete action."""

    model = Trip
    serializer_class = TripSerializer
    filterset_fields = ["vehicle", "driver", "status"]
    search_fields = ["origin", "destination", "purpose", "vehicle__plate_number"]
    action_permissions = {"complete": "fleet.update"}

    @action(detail=True, methods=["post"])
    def complete(self, request, pk=None):
        """Complete the trip and update the vehicle odometer."""
        try:
            trip = services.complete_trip(self.get_object(), end_odometer=request.data.get("end_odometer"), user=request.user)
        except Exception as exc:
            return Response({"detail": str(exc)}, status=400)
        return Response(self.get_serializer(trip).data)


class FleetSummaryView(APIView):
    """Fleet overview counters."""

    def get(self, request):
        company = resolve_company(request)
        if company is None:
            return Response({"detail": "No company in scope."}, status=400)
        return Response(services.fleet_summary(company))


router = DefaultRouter()
router.register("fleet/vehicles", VehicleViewSet, basename="fleet-vehicles")
router.register("fleet/drivers", DriverViewSet, basename="fleet-drivers")
router.register("fleet/fuel-logs", FuelLogViewSet, basename="fleet-fuel-logs")
router.register("fleet/maintenance", VehicleMaintenanceViewSet, basename="fleet-maintenance")
router.register("fleet/trips", TripViewSet, basename="fleet-trips")

from django.urls import path  # noqa: E402

urlpatterns = [path("fleet/summary/", FleetSummaryView.as_view(), name="api_fleet_summary")]
