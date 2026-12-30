"""REST API for analytics, forecasts, insights and the AI assistant."""

from django.urls import path
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.api import resolve_company

from . import services


class _CompanyAPIView(APIView):
    """Base view resolving the active company."""

    def company(self, request):
        return resolve_company(request)


class OverviewAPIView(_CompanyAPIView):
    """Dashboard KPI metrics."""

    def get(self, request):
        company = self.company(request)
        if company is None:
            return Response({"detail": "No company in scope."}, status=400)
        return Response(services.dashboard_metrics(company))


class SalesForecastAPIView(_CompanyAPIView):
    """Monthly revenue history and forecast."""

    def get(self, request):
        company = self.company(request)
        if company is None:
            return Response({"detail": "No company in scope."}, status=400)
        try:
            periods = max(1, min(int(request.query_params.get("periods", 3)), 12))
        except ValueError:
            periods = 3
        return Response(services.sales_forecast(company, periods))


class InventoryForecastAPIView(_CompanyAPIView):
    """Inventory demand forecast and reorder suggestions."""

    def get(self, request):
        company = self.company(request)
        if company is None:
            return Response({"detail": "No company in scope."}, status=400)
        return Response(services.inventory_demand_forecast(company))


class ExpenseAnalysisAPIView(_CompanyAPIView):
    """Expense breakdown and monthly trend."""

    def get(self, request):
        company = self.company(request)
        if company is None:
            return Response({"detail": "No company in scope."}, status=400)
        return Response(services.expense_analysis(company))


class HrAnalyticsAPIView(_CompanyAPIView):
    """HR metrics."""

    def get(self, request):
        company = self.company(request)
        if company is None:
            return Response({"detail": "No company in scope."}, status=400)
        return Response(services.hr_analytics(company))


class InsightsAPIView(_CompanyAPIView):
    """Rule-based company insights."""

    def get(self, request):
        company = self.company(request)
        if company is None:
            return Response({"detail": "No company in scope."}, status=400)
        return Response({"insights": services.company_insights(company)})


class AssistantAPIView(_CompanyAPIView):
    """AI chat assistant: POST {"question": "..."}."""

    def post(self, request):
        company = self.company(request)
        if company is None:
            return Response({"detail": "No company in scope."}, status=400)
        question = request.data.get("question", "")
        return Response(services.assistant_reply(question, company, request.user))


class SmartSearchAPIView(_CompanyAPIView):
    """Natural-language search over company records."""

    def get(self, request):
        company = self.company(request)
        if company is None:
            return Response({"detail": "No company in scope."}, status=400)
        return Response(services.smart_search(company, request.query_params.get("q", ""), request.user))


class ReportSummaryAPIView(_CompanyAPIView):
    """Narrative summary of a standard report."""

    def get(self, request, report_type):
        from apps.reports.services import build_report

        company = self.company(request)
        if company is None:
            return Response({"detail": "No company in scope."}, status=400)
        try:
            report = build_report(company, report_type)
        except Exception as exc:
            return Response({"detail": str(exc)}, status=400)
        return Response({"report_type": report_type, "title": report["title"], "summary": services.summarize_report(company, report)})


urlpatterns = [
    path("analytics/overview/", OverviewAPIView.as_view(), name="api_analytics_overview"),
    path("analytics/sales-forecast/", SalesForecastAPIView.as_view(), name="api_analytics_sales_forecast"),
    path("analytics/inventory-forecast/", InventoryForecastAPIView.as_view(), name="api_analytics_inventory_forecast"),
    path("analytics/expense-analysis/", ExpenseAnalysisAPIView.as_view(), name="api_analytics_expense_analysis"),
    path("analytics/hr/", HrAnalyticsAPIView.as_view(), name="api_analytics_hr"),
    path("analytics/insights/", InsightsAPIView.as_view(), name="api_analytics_insights"),
    path("analytics/ai/chat/", AssistantAPIView.as_view(), name="api_ai_chat"),
    path("analytics/ai/search/", SmartSearchAPIView.as_view(), name="api_ai_search"),
    path("analytics/ai/summary/<str:report_type>/", ReportSummaryAPIView.as_view(), name="api_ai_report_summary"),
]
