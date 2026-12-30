"""REST API for chat rooms, messages, read receipts and file sharing."""

from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.routers import DefaultRouter

from apps.accounts.models import User
from apps.core.api import ReadOnlyTenantViewSet, TenantModelSerializer, TenantViewSet

from . import services
from .models import ChatRoom, Message, MessageRead, RoomMembership


class MemberSerializer(serializers.ModelSerializer):
    """Short user representation for room members."""

    name = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ("id", "name", "email", "avatar")

    def get_name(self, obj):
        return obj.get_full_name() or obj.email


class MessageReadSerializer(serializers.ModelSerializer):
    user_name = serializers.CharField(source="user.get_full_name", read_only=True)

    class Meta:
        model = MessageRead
        fields = ("user", "user_name", "read_at")


class MessageSerializer(TenantModelSerializer):
    """Chat message serializer."""

    sender_name = serializers.SerializerMethodField()
    reads = MessageReadSerializer(many=True, read_only=True)
    attachment_url = serializers.SerializerMethodField()

    class Meta(TenantModelSerializer.Meta):
        model = Message
        fields = ("id", "room", "sender", "sender_name", "body", "attachment", "attachment_url", "attachment_name", "edited_at", "reads", "created_at")
        read_only_fields = ("room", "sender", "attachment_name", "edited_at", "reads", "created_at")

    def get_sender_name(self, obj):
        return obj.sender.get_full_name() or obj.sender.email

    def get_attachment_url(self, obj):
        try:
            return obj.attachment.url if obj.attachment else ""
        except Exception:
            return ""


class RoomSerializer(TenantModelSerializer):
    """Chat room serializer with member list and unread counter."""

    members = MemberSerializer(many=True, read_only=True)
    display_name = serializers.SerializerMethodField()
    unread_count = serializers.SerializerMethodField()
    last_message = serializers.SerializerMethodField()

    class Meta(TenantModelSerializer.Meta):
        model = ChatRoom
        fields = ("id", "name", "room_type", "members", "display_name", "unread_count", "last_message", "created_at", "updated_at")
        read_only_fields = ("room_type", "created_by", "created_at", "updated_at")

    def get_display_name(self, obj):
        return obj.display_name_for(self.context["request"].user)

    def get_unread_count(self, obj):
        return services.unread_count(obj, self.context["request"].user)

    def get_last_message(self, obj):
        message = services.room_last_message(obj)
        if message is None:
            return None
        return {"id": message.pk, "body": message.body, "sender_id": message.sender_id, "created_at": message.created_at}


class RoomViewSet(TenantViewSet):
    """Chat rooms of the signed-in user."""

    model = ChatRoom
    serializer_class = RoomSerializer
    search_fields = ["name"]
    ordering_fields = ["updated_at", "created_at"]
    action_permissions = {"direct": "messaging.create", "messages": "messaging.view"}

    def get_queryset(self):
        company = self.get_company()
        if company is None:
            return ChatRoom.all_objects.none()
        return services.rooms_for_user(company, self.request.user).prefetch_related("members")

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["request"] = self.request
        return context

    def create(self, request, *args, **kwargs):
        """Create a group chat with name and member_ids."""
        company = self.get_company()
        if company is None:
            return Response({"detail": "No company in scope."}, status=400)
        name = request.data.get("name", "")
        member_ids = request.data.get("member_ids") or []
        if isinstance(member_ids, (str, int)):
            member_ids = [member_ids]
        users = list(User.objects.filter(pk__in=member_ids, company=company))
        try:
            room = services.create_group_room(company, name, users, request.user)
        except Exception as exc:
            return Response({"detail": str(exc)}, status=400)
        return Response(self.get_serializer(room).data, status=201)

    def perform_destroy(self, instance):
        if not RoomMembership.all_objects.filter(room=instance, user=self.request.user).exists():
            from rest_framework.exceptions import PermissionDenied

            raise PermissionDenied("Not a member of this room.")
        instance.delete()

    @action(detail=False, methods=["post"])
    def direct(self, request):
        """Get or create a direct chat with another company user."""
        company = self.get_company()
        if company is None:
            return Response({"detail": "No company in scope."}, status=400)
        other = User.objects.filter(pk=request.data.get("user_id"), company=company).first()
        if other is None:
            return Response({"user_id": ["User not found in the active company."]}, status=400)
        try:
            room = services.get_or_create_direct_room(company, request.user, other)
        except Exception as exc:
            return Response({"detail": str(exc)}, status=400)
        return Response(self.get_serializer(room).data)

    @action(detail=True, methods=["get", "post"], parser_classes=[MultiPartParser, FormParser, JSONParser])
    def messages(self, request, pk=None):
        """List messages or send a new one (text and/or attachment)."""
        room = self.get_object()
        if request.method.lower() == "post":
            try:
                message = services.send_message(room, request.user, request.data.get("body", ""), request.FILES.get("attachment"))
            except Exception as exc:
                return Response({"detail": str(exc)}, status=400)
            return Response(MessageSerializer(message, context=self.get_serializer_context()).data, status=201)
        queryset = Message.all_objects.filter(room=room).select_related("sender").prefetch_related("reads__user")
        return Response(MessageSerializer(queryset[:200], many=True, context=self.get_serializer_context()).data)

    @action(detail=True, methods=["post"])
    def read(self, request, pk=None):
        """Mark all messages in the room as read."""
        room = self.get_object()
        count = services.mark_room_read(room, request.user)
        return Response({"marked_read": count})

    @action(detail=True, methods=["post"], url_path="add-member")
    def add_member(self, request, pk=None):
        """Add a user to a group chat."""
        room = self.get_object()
        company = self.get_company()
        user = User.objects.filter(pk=request.data.get("user_id"), company=company).first()
        if user is None:
            return Response({"user_id": ["User not found in the active company."]}, status=400)
        try:
            services.add_member(room, user, request.user)
        except Exception as exc:
            return Response({"detail": str(exc)}, status=400)
        return Response(self.get_serializer(room).data)


class MessageViewSet(ReadOnlyTenantViewSet):
    """Messages in rooms the signed-in user belongs to."""

    model = Message
    serializer_class = MessageSerializer
    filterset_fields = ["room"]
    search_fields = ["body"]
    ordering_fields = ["created_at"]

    def get_queryset(self):
        company = self.get_company()
        if company is None:
            return Message.all_objects.none()
        return (
            Message.all_objects.filter(company=company, room__members=self.request.user)
            .select_related("sender")
            .prefetch_related("reads__user")
            .distinct()
        )


router = DefaultRouter()
router.register("messaging/rooms", RoomViewSet, basename="messaging-rooms")
router.register("messaging/messages", MessageViewSet, basename="messaging-messages")
