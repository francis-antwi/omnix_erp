"""REST API for integrations and webhooks."""

from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.routers import DefaultRouter

from apps.core.api import ReadOnlyTenantViewSet, TenantModelSerializer, TenantViewSet

from . import services
from .models import Integration, IntegrationLog, WebhookEndpoint


class IntegrationSerializer(TenantModelSerializer):
    """Integration serializer (credentials are write-only)."""

    class Meta(TenantModelSerializer.Meta):
        model = Integration
        fields = ("id", "name", "provider", "category", "credentials", "is_active", "status", "last_sync_at", "notes", "created_at", "updated_at")
        read_only_fields = ("status", "last_sync_at", "created_at", "updated_at")
        extra_kwargs = {"credentials": {"write_only": True, "required": False}}


class IntegrationViewSet(TenantViewSet):
    """Third-party integrations."""

    model = Integration
    serializer_class = IntegrationSerializer
    filterset_fields = ["category", "is_active", "status"]
    search_fields = ["name", "provider"]
    action_permissions = {"test": "integrations.update"}

    @action(detail=True, methods=["post"])
    def test(self, request, pk=None):
        """Validate stored credentials JSON and mark the integration active."""
        integration = self.get_object()
        try:
            credentials = services.parse_credentials(integration)
        except Exception as exc:
            integration.status = "error"
            integration.save(update_fields=["status", "updated_at"])
            return Response({"detail": str(exc)}, status=400)
        integration.status = "active" if integration.is_active and credentials else "inactive"
        integration.last_sync_at = __import__("django.utils.timezone", fromlist=["timezone"]).now() if integration.status == "active" else integration.last_sync_at
        integration.save(update_fields=["status", "last_sync_at", "updated_at"])
        return Response({"detail": "Credentials parsed.", "keys": sorted(credentials.keys()), "status": integration.status})


class WebhookEndpointSerializer(TenantModelSerializer):
    """Webhook serializer (secret is write-only)."""

    class Meta(TenantModelSerializer.Meta):
        model = WebhookEndpoint
        fields = ("id", "name", "url", "secret", "events", "is_active", "last_triggered_at", "created_at", "updated_at")
        read_only_fields = ("last_triggered_at", "created_at", "updated_at")
        extra_kwargs = {"secret": {"write_only": True, "required": False}}


class WebhookEndpointViewSet(TenantViewSet):
    """Outbound webhooks with a test action."""

    model = WebhookEndpoint
    serializer_class = WebhookEndpointSerializer
    filterset_fields = ["is_active"]
    search_fields = ["name", "url", "events"]
    action_permissions = {"test": "integrations.update"}

    @action(detail=True, methods=["post"])
    def test(self, request, pk=None):
        """Send a ping event to the endpoint."""
        result = services.test_webhook(self.get_object())
        return Response(result, status=200 if result["success"] else 502)


class IntegrationLogSerializer(TenantModelSerializer):
    class Meta(TenantModelSerializer.Meta):
        model = IntegrationLog
        fields = ("id", "integration", "webhook", "action", "status", "message", "created_at")
        read_only_fields = fields


class IntegrationLogViewSet(ReadOnlyTenantViewSet):
    """Integration and webhook delivery logs."""

    model = IntegrationLog
    serializer_class = IntegrationLogSerializer
    filterset_fields = ["status", "action", "webhook", "integration"]


router = DefaultRouter()
router.register("integrations", IntegrationViewSet, basename="integrations")
router.register("integrations/webhooks", WebhookEndpointViewSet, basename="integrations-webhooks")
router.register("integrations/logs", IntegrationLogViewSet, basename="integrations-logs")
