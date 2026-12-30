"""REST API for helpdesk."""

from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.routers import DefaultRouter

from apps.core.api import TenantModelSerializer, TenantViewSet

from . import services
from .models import SlaPolicy, Ticket, TicketCategory, TicketReply


class TicketCategorySerializer(TenantModelSerializer):
    class Meta(TenantModelSerializer.Meta):
        model = TicketCategory


class SlaPolicySerializer(TenantModelSerializer):
    class Meta(TenantModelSerializer.Meta):
        model = SlaPolicy


class TicketReplySerializer(TenantModelSerializer):
    """Ticket reply serializer."""

    author_name = serializers.CharField(source="author.get_full_name", read_only=True, default="")

    class Meta(TenantModelSerializer.Meta):
        model = TicketReply
        read_only_fields = ("company", "created_by", "created_at", "updated_at", "author")


class TicketSerializer(TenantModelSerializer):
    """Ticket serializer with replies and SLA info."""

    replies = TicketReplySerializer(many=True, read_only=True)
    is_overdue = serializers.BooleanField(read_only=True)
    category_name = serializers.CharField(source="category.name", read_only=True, default="")

    class Meta(TenantModelSerializer.Meta):
        model = Ticket
        read_only_fields = ("company", "created_by", "created_at", "updated_at", "number", "sla", "due_at", "resolved_at")


class TicketViewSet(TenantViewSet):
    """Tickets with reply, resolve and reopen actions."""

    model = Ticket
    serializer_class = TicketSerializer
    filterset_fields = ["status", "priority", "category", "assigned_to"]
    search_fields = ["number", "subject", "description", "requester_name", "requester_email"]
    ordering_fields = ["created_at", "due_at", "priority"]
    prefetch_related_fields = ("replies",)

    def perform_create(self, serializer):
        company = self.get_company()
        if company is None:
            raise serializers.ValidationError({"detail": "No company in scope."})
        data = serializer.validated_data
        ticket = services.create_ticket(
            company,
            subject=data.get("subject", ""),
            description=data.get("description", ""),
            priority=data.get("priority", "medium"),
            category=data.get("category"),
            requester=data.get("requester") or self.request.user,
            requester_name=data.get("requester_name", ""),
            requester_email=data.get("requester_email", ""),
            user=self.request.user,
            attachment=data.get("attachment"),
        )
        ticket.assigned_to = data.get("assigned_to")
        if ticket.assigned_to:
            ticket.save(update_fields=["assigned_to"])
        serializer.instance = ticket

    @action(detail=True, methods=["post"])
    def reply(self, request, pk=None):
        """Add a reply or internal note."""
        ticket = self.get_object()
        body = request.data.get("body", "")
        if not body:
            return Response({"body": ["This field is required."]}, status=400)
        reply = services.add_reply(ticket, request.user, body, is_internal=bool(request.data.get("is_internal")))
        return Response(TicketReplySerializer(reply, context=self.get_serializer_context()).data, status=201)

    @action(detail=True, methods=["post"])
    def resolve(self, request, pk=None):
        """Resolve the ticket."""
        ticket = services.resolve_ticket(self.get_object(), request.user)
        return Response(self.get_serializer(ticket).data)

    @action(detail=True, methods=["post"])
    def reopen(self, request, pk=None):
        """Reopen the ticket."""
        ticket = services.reopen_ticket(self.get_object(), request.user)
        return Response(self.get_serializer(ticket).data)


class CategoryViewSet(TenantViewSet):
    model = TicketCategory
    serializer_class = TicketCategorySerializer
    search_fields = ["name"]


class SlaPolicyViewSet(TenantViewSet):
    model = SlaPolicy
    serializer_class = SlaPolicySerializer
    filterset_fields = ["priority"]
    search_fields = ["name"]


class TicketReplyViewSet(TenantViewSet):
    model = TicketReply
    serializer_class = TicketReplySerializer
    filterset_fields = ["ticket", "is_internal"]


router = DefaultRouter()
router.register("helpdesk/tickets", TicketViewSet, basename="helpdesk-tickets")
router.register("helpdesk/categories", CategoryViewSet, basename="helpdesk-categories")
router.register("helpdesk/sla-policies", SlaPolicyViewSet, basename="helpdesk-sla-policies")
router.register("helpdesk/replies", TicketReplyViewSet, basename="helpdesk-replies")
