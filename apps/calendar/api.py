"""REST API for calendar events and the aggregated feed."""

from datetime import date, timedelta

from django.urls import path
from django.utils import timezone
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.routers import DefaultRouter
from rest_framework.views import APIView

from apps.core.api import TenantModelSerializer, TenantViewSet, resolve_company

from . import services
from .models import Event


class EventSerializer(TenantModelSerializer):
    """Calendar event serializer."""

    event_type_display = serializers.CharField(source="get_event_type_display", read_only=True)

    class Meta(TenantModelSerializer.Meta):
        model = Event


class EventViewSet(TenantViewSet):
    """Company events. Filter by start/end query parameters (ISO dates)."""

    model = Event
    serializer_class = EventSerializer
    filterset_fields = ["event_type", "all_day"]
    search_fields = ["title", "description", "location"]
    ordering_fields = ["start", "created_at"]

    def get_queryset(self):
        qs = super().get_queryset()
        start = self.request.query_params.get("start")
        end = self.request.query_params.get("end")
        if start:
            qs = qs.filter(start__date__gte=start)
        if end:
            qs = qs.filter(start__date__lte=end)
        return qs


class CalendarFeedView(APIView):
    """Aggregated feed of events, holidays, leave and deadlines."""

    def get(self, request):
        company = resolve_company(request)
        if company is None:
            return Response({"detail": "No company in scope."}, status=400)
        today = timezone.localdate()
        try:
            start = date.fromisoformat(request.query_params.get("start") or today.replace(day=1).isoformat())
            end = date.fromisoformat(request.query_params.get("end") or (today + timedelta(days=45)).isoformat())
        except ValueError:
            return Response({"detail": "Dates must use the YYYY-MM-DD format."}, status=400)
        return Response({"start": start, "end": end, "items": services.calendar_feed(company, start, end)})


router = DefaultRouter()
router.register("calendar/events", EventViewSet, basename="calendar-events")

urlpatterns = [path("calendar/feed/", CalendarFeedView.as_view(), name="api_calendar_feed")]
