"""REST API for CRM."""

from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.routers import DefaultRouter
from rest_framework.views import APIView

from apps.core.api import TenantModelSerializer, TenantViewSet, resolve_company

from . import services
from .models import Campaign, Contact, CrmNote, CrmTask, EmailTracking, FollowUp, Lead, Opportunity


class CampaignSerializer(TenantModelSerializer):
    class Meta(TenantModelSerializer.Meta):
        model = Campaign


from rest_framework import serializers  # noqa: E402


class LeadSerializer(TenantModelSerializer):
    """Lead serializer."""

    status_display = serializers.CharField(source="get_status_display", read_only=True)

    class Meta(TenantModelSerializer.Meta):
        model = Lead
        read_only_fields = ("company", "created_by", "created_at", "updated_at", "customer")


class LeadViewSet(TenantViewSet):
    """Leads with a convert action."""

    model = Lead
    serializer_class = LeadSerializer
    filterset_fields = ["status", "source", "assigned_to", "campaign"]
    search_fields = ["name", "company_name", "email", "phone"]
    ordering_fields = ["created_at", "estimated_value"]
    action_permissions = {"convert": "crm.update"}

    @action(detail=True, methods=["post"])
    def convert(self, request, pk=None):
        """Convert the lead into a customer and opportunity."""
        opportunity = services.convert_lead(self.get_object(), request.user)
        return Response(OpportunitySerializer(opportunity, context=self.get_serializer_context()).data, status=201)


class ContactSerializer(TenantModelSerializer):
    class Meta(TenantModelSerializer.Meta):
        model = Contact


class OpportunitySerializer(TenantModelSerializer):
    """Opportunity serializer."""

    customer_name = serializers.CharField(source="customer.name", read_only=True, default="")

    class Meta(TenantModelSerializer.Meta):
        model = Opportunity


class OpportunityViewSet(TenantViewSet):
    """Opportunities with win/lose actions."""

    model = Opportunity
    serializer_class = OpportunitySerializer
    filterset_fields = ["stage", "customer", "owner", "campaign"]
    search_fields = ["name", "customer__name", "notes"]
    ordering_fields = ["amount", "expected_close_date", "created_at"]
    select_related_fields = ("customer",)
    action_permissions = {"win": "crm.update", "lose": "crm.update"}

    @action(detail=True, methods=["post"])
    def win(self, request, pk=None):
        """Mark the opportunity as won."""
        opportunity = services.win_opportunity(self.get_object(), request.user)
        return Response(self.get_serializer(opportunity).data)

    @action(detail=True, methods=["post"])
    def lose(self, request, pk=None):
        """Mark the opportunity as lost."""
        opportunity = services.lose_opportunity(self.get_object(), request.user)
        return Response(self.get_serializer(opportunity).data)


class FollowUpSerializer(TenantModelSerializer):
    class Meta(TenantModelSerializer.Meta):
        model = FollowUp


class CrmTaskSerializer(TenantModelSerializer):
    class Meta(TenantModelSerializer.Meta):
        model = CrmTask


class CrmNoteSerializer(TenantModelSerializer):
    class Meta(TenantModelSerializer.Meta):
        model = CrmNote


class EmailTrackingSerializer(TenantModelSerializer):
    """Tracked email serializer; send=true sends the email with a tracking pixel."""

    send = serializers.BooleanField(write_only=True, required=False)

    class Meta(TenantModelSerializer.Meta):
        model = EmailTracking
        read_only_fields = ("company", "created_by", "created_at", "updated_at", "token", "sent_at", "opened_at", "opens_count")

    def create(self, validated_data):
        validated_data.pop("send", None)
        return super().create(validated_data)


class EmailTrackingViewSet(TenantViewSet):
    """Tracked emails."""

    model = EmailTracking
    serializer_class = EmailTrackingSerializer
    filterset_fields = ["lead", "opportunity"]
    search_fields = ["recipient_email", "subject"]

    def perform_create(self, serializer):
        tracking = super().perform_create(serializer) or serializer.instance
        if self.request.data.get("send"):
            services.send_tracked_email(tracking)
        return tracking


class CampaignViewSet(TenantViewSet):
    model = Campaign
    serializer_class = CampaignSerializer
    filterset_fields = ["status", "channel"]
    search_fields = ["name", "channel"]


class ContactViewSet(TenantViewSet):
    model = Contact
    serializer_class = ContactSerializer
    filterset_fields = ["customer", "lead"]
    search_fields = ["first_name", "last_name", "email", "phone", "position"]


class FollowUpViewSet(TenantViewSet):
    model = FollowUp
    serializer_class = FollowUpSerializer
    filterset_fields = ["completed", "channel", "assigned_to", "lead", "opportunity", "customer"]
    search_fields = ["subject", "notes"]
    ordering_fields = ["due_date"]


class CrmTaskViewSet(TenantViewSet):
    model = CrmTask
    serializer_class = CrmTaskSerializer
    filterset_fields = ["status", "priority", "assigned_to"]
    search_fields = ["title", "notes"]
    ordering_fields = ["due_date"]


class CrmNoteViewSet(TenantViewSet):
    model = CrmNote
    serializer_class = CrmNoteSerializer
    filterset_fields = ["lead", "opportunity", "customer"]


class PipelineSummaryView(APIView):
    """Opportunity pipeline grouped by stage."""

    def get(self, request):
        company = resolve_company(request)
        if company is None:
            return Response({"detail": "No company in scope."}, status=400)
        return Response(services.pipeline_summary(company))


router = DefaultRouter()
router.register("crm/leads", LeadViewSet, basename="crm-leads")
router.register("crm/contacts", ContactViewSet, basename="crm-contacts")
router.register("crm/opportunities", OpportunityViewSet, basename="crm-opportunities")
router.register("crm/follow-ups", FollowUpViewSet, basename="crm-follow-ups")
router.register("crm/tasks", CrmTaskViewSet, basename="crm-tasks")
router.register("crm/notes", CrmNoteViewSet, basename="crm-notes")
router.register("crm/campaigns", CampaignViewSet, basename="crm-campaigns")
router.register("crm/emails", EmailTrackingViewSet, basename="crm-emails")

from django.urls import path  # noqa: E402

urlpatterns = [
    path("crm/pipeline/", PipelineSummaryView.as_view(), name="api_crm_pipeline"),
]
