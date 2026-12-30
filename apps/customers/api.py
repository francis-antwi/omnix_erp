"""REST API for customers."""

from rest_framework.routers import DefaultRouter

from apps.core.api import TenantModelSerializer, TenantViewSet

from .models import Customer


class CustomerSerializer(TenantModelSerializer):
    """Customer serializer."""

    class Meta(TenantModelSerializer.Meta):
        model = Customer


class CustomerViewSet(TenantViewSet):
    """Customers of the active company."""

    model = Customer
    serializer_class = CustomerSerializer
    filterset_fields = ["customer_type", "is_active", "city", "country"]
    search_fields = ["name", "email", "phone", "contact_person", "tax_id"]
    ordering_fields = ["name", "created_at"]


router = DefaultRouter()
router.register("customers", CustomerViewSet, basename="customers")
