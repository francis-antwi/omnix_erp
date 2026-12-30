"""REST API for notifications and channel preferences."""

from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.routers import DefaultRouter
from rest_framework.views import APIView

from apps.core.api import ReadOnlyTenantViewSet, TenantModelSerializer

from . import services
from .models import Notification, NotificationLog, NotificationPreference


class NotificationSerializer(TenantModelSerializer):
    """In-app notification serializer."""

    class Meta(TenantModelSerializer.Meta):
        model = Notification
        fields = ("id", "title", "message", "level", "category", "action_url", "is_read", "read_at", "metadata", "created_at")
        read_only_fields = fields


class NotificationViewSet(ReadOnlyTenantViewSet):
    """Notifications of the signed-in user."""

    model = Notification
    serializer_class = NotificationSerializer
    filterset_fields = ["is_read", "level", "category"]
    search_fields = ["title", "message"]
    ordering_fields = ["created_at"]

    def get_queryset(self):
        qs = Notification.all_objects.filter(recipient=self.request.user).select_related("recipient")
        company = self.get_company()
        if company is not None:
            qs = qs.filter(company=company)
        return qs

    def get_queryset_for_readonly(self):  # pragma: no cover - helper kept for clarity
        return self.get_queryset()

    @action(detail=True, methods=["post"], url_path="mark-read")
    def mark_read(self, request, pk=None):
        """Mark one notification as read."""
        notification = self.get_object()
        notification.mark_read()
        return Response(self.get_serializer(notification).data)

    @action(detail=False, methods=["post"], url_path="mark-all-read")
    def mark_all_read(self, request):
        """Mark all notifications of the current user as read."""
        count = services.mark_all_read(request.user)
        return Response({"detail": f"{count} notifications marked as read."})

    @action(detail=False, methods=["get"], url_path="unread-count")
    def unread_count(self, request):
        """Return the unread notification count."""
        return Response({"unread": services.unread_count(request.user)})


class NotificationPreferenceSerializer(serializers.ModelSerializer):
    """Notification channel preference serializer."""

    class Meta:
        model = NotificationPreference
        fields = ("in_app_enabled", "email_enabled", "sms_enabled", "whatsapp_enabled", "push_enabled")


class NotificationPreferenceView(APIView):
    """Read and update the signed-in user's notification preferences."""

    def get(self, request):
        preference = services.get_preference(request.user)
        return Response(NotificationPreferenceSerializer(preference).data)

    def patch(self, request):
        preference = services.get_preference(request.user)
        serializer = NotificationPreferenceSerializer(preference, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class SendNotificationSerializer(serializers.Serializer):
    """Input for manually sending a notification through several channels."""

    user = serializers.IntegerField()
    title = serializers.CharField(max_length=180)
    message = serializers.CharField()
    level = serializers.ChoiceField(choices=["info", "success", "warning", "error"], default="info")
    channels = serializers.ListField(child=serializers.ChoiceField(choices=["in_app", "email", "sms", "whatsapp", "push"]), required=False)
    action_url = serializers.CharField(required=False, allow_blank=True, default="")


class SendNotificationView(APIView):
    """Send a notification to a company user (permission notifications.create)."""

    def post(self, request):
        from apps.core.permissions import user_has_perm

        if not user_has_perm(request.user, "notifications.create"):
            return Response({"detail": "You do not have permission to send notifications."}, status=403)
        serializer = SendNotificationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        from apps.accounts.models import User

        company = self.get_company() if hasattr(self, "get_company") else None
        from apps.core.api import resolve_company

        company = resolve_company(request)
        user = User.objects.filter(pk=data["user"], company=company).first() if company else None
        if user is None:
            return Response({"user": ["User not found in the active company."]}, status=400)
        notification = services.notify(
            user,
            data["title"],
            data["message"],
            level=data["level"],
            channels=data.get("channels") or ["in_app"],
            action_url=data.get("action_url", ""),
            category="manual",
            company=company,
        )
        return Response(NotificationSerializer(notification).data, status=201)


class NotificationLogSerializer(TenantModelSerializer):
    """Delivery log serializer."""

    class Meta(TenantModelSerializer.Meta):
        model = NotificationLog
        fields = ("id", "notification", "channel", "recipient", "subject", "status", "provider", "error", "sent_at", "created_at")
        read_only_fields = fields


class NotificationLogViewSet(ReadOnlyTenantViewSet):
    """Delivery logs for auditing channels."""

    model = NotificationLog
    serializer_class = NotificationLogSerializer
    filterset_fields = ["channel", "status"]

    def get_queryset(self):
        qs = NotificationLog.all_objects.all()
        company = self.get_company()
        if not self.request.user.is_superuser and company is None:
            return qs.none()
        return qs.filter(company=company) if company is not None else qs


router = DefaultRouter()
router.register("notifications", NotificationViewSet, basename="notifications")
router.register("notifications/logs", NotificationLogViewSet, basename="notifications-logs")

from django.urls import path  # noqa: E402

urlpatterns = [
    path("notifications/preferences/", NotificationPreferenceView.as_view(), name="api_notification_preferences"),
    path("notifications/send/", SendNotificationView.as_view(), name="api_notification_send"),
]
