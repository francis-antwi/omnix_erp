"""Read-only REST API for audit logs."""

from rest_framework import serializers

from apps.core.api import ReadOnlyTenantViewSet, TenantModelSerializer

from .models import ActivityLog


class ActivityLogSerializer(TenantModelSerializer):
    """Activity log serializer."""

    user_name = serializers.CharField(source="user.get_full_name", read_only=True, default="")

    class Meta(TenantModelSerializer.Meta):
        model = ActivityLog
        fields = ("id", "user", "user_name", "action", "method", "path", "object_repr", "status_code", "ip_address", "metadata", "created_at")
        read_only_fields = fields


class ActivityLogViewSet(ReadOnlyTenantViewSet):
    """Audit trail (read-only)."""

    model = ActivityLog
    serializer_class = ActivityLogSerializer
    filterset_fields = ["action", "user"]
    search_fields = ["path", "object_repr", "ip_address"]
    ordering_fields = ["created_at"]

    def get_queryset(self):
        from apps.core.api import resolve_company

        qs = ActivityLog.all_objects.select_related("user").all()
        user = self.request.user
        company = resolve_company(self.request)
        if user.is_superuser and company is None:
            return qs
        if company is None:
            return qs.none()
        return qs.filter(company=company)


from rest_framework.routers import DefaultRouter  # noqa: E402

router = DefaultRouter()
router.register("audit/activity", ActivityLogViewSet, basename="audit-activity")
