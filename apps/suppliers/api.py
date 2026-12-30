"""REST API for suppliers."""

from rest_framework.routers import DefaultRouter

from apps.core.api import TenantModelSerializer, TenantViewSet

from .models import Supplier


class SupplierSerializer(TenantModelSerializer):
    """Supplier serializer."""

    class Meta(TenantModelSerializer.Meta):
        model = Supplier
        read_only_fields = ("company", "created_by", "created_at", "updated_at", "rating")


class SupplierViewSet(TenantViewSet):
    """Suppliers of the active company."""

    model = Supplier
    serializer_class = SupplierSerializer
    filterset_fields = ["is_active", "city", "country"]
    search_fields = ["name", "email", "phone", "contact_person", "tax_id"]
    ordering_fields = ["name", "rating", "created_at"]


router = DefaultRouter()
router.register("suppliers", SupplierViewSet, basename="suppliers")
