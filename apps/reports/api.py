"""REST API for reports and report schedules."""

from django.urls import path
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.routers import DefaultRouter
from rest_framework.views import APIView

from apps.core.api import TenantModelSerializer, TenantViewSet, resolve_company

from . import services
from .models import ReportSchedule


class ReportScheduleSerializer(TenantModelSerializer):
    """Report schedule serializer."""

    class Meta(TenantModelSerializer.Meta):
        model = ReportSchedule
        read_only_fields = ("company", "created_by", "created_at", "updated_at", "last_run")

    def validate_recipients(self, value):
        emails = [e.strip() for e in (value or "").split(",") if e.strip()]
        if not emails or any("@" not in email for email in emails):
            raise serializers.ValidationError("Enter comma separated email addresses.")
        return value


from rest_framework import serializers  # noqa: E402


class ReportScheduleViewSet(TenantViewSet):
    """Scheduled reports with a run-now action."""

    model = ReportSchedule
    serializer_class = ReportScheduleSerializer
    filterset_fields = ["report_type", "frequency", "is_active"]
    search_fields = ["name", "recipients"]
    action_permissions = {"run": "reports.update"}

    @action(detail=True, methods=["post"])
    def run(self, request, pk=None):
        """Generate and email the report now."""
        try:
            schedule = services.run_schedule(self.get_object(), force=True)
        except Exception as exc:
            return Response({"detail": str(exc)}, status=400)
        return Response(self.get_serializer(schedule).data)


class ReportTypesAPIView(APIView):
    """List available report types and formats."""

    def get(self, request):
        return Response({"reports": [{"key": key, "label": label} for key, label in services.available_reports()], "formats": ["pdf", "excel", "csv"]})


class ReportExportAPIView(APIView):
    """Download a report in the requested format."""

    def get(self, request, report_type):
        company = resolve_company(request)
        if company is None:
            return Response({"detail": "No company in scope."}, status=400)
        try:
            return services.export_report(company, report_type, request.query_params.get("format", "pdf"))
        except Exception as exc:
            return Response({"detail": str(exc)}, status=400)


class ReportPreviewAPIView(APIView):
    """Return the first rows of a report as JSON."""

    def get(self, request, report_type):
        company = resolve_company(request)
        if company is None:
            return Response({"detail": "No company in scope."}, status=400)
        try:
            report = services.build_report(company, report_type)
        except Exception as exc:
            return Response({"detail": str(exc)}, status=400)
        return Response({"title": report["title"], "headers": report["headers"], "rows": report["rows"][:50], "total_rows": len(report["rows"])})


router = DefaultRouter()
router.register("reports/schedules", ReportScheduleViewSet, basename="reports-schedules")

urlpatterns = [
    path("reports/types/", ReportTypesAPIView.as_view(), name="api_report_types"),
    path("reports/export/<str:report_type>/", ReportExportAPIView.as_view(), name="api_report_export"),
    path("reports/preview/<str:report_type>/", ReportPreviewAPIView.as_view(), name="api_report_preview"),
]
