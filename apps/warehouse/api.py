"""REST API for warehouses."""

from rest_framework.routers import DefaultRouter

from apps.core.api import TenantModelSerializer, TenantViewSet

from .models import Warehouse


class WarehouseSerializer(TenantModelSerializer):
    """Warehouse serializer."""

    class Meta(TenantModelSerializer.Meta):
        model = Warehouse


class WarehouseViewSet(TenantViewSet):
    """Warehouses of the active company."""

    model = Warehouse
    serializer_class = WarehouseSerializer
    filterset_fields = ["is_active", "is_default", "branch", "city"]
    search_fields = ["name", "code", "city", "manager_name"]
    ordering_fields = ["name", "code"]


router = DefaultRouter()
router.register("warehouses", WarehouseViewSet, basename="warehouses")
