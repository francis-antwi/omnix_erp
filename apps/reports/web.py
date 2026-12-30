"""Web URLs and module registry for reports."""

from django.urls import path

from apps.core.crud import crud_urlpatterns
from apps.core.registry import Module, register_modules

from .models import ReportSchedule
from .views import builder, export_module_view, export_view, schedule_run

app_name = "reports"

MODULES = register_modules(
    [
        Module(app_label="reports", slug="report-schedules", model=ReportSchedule, label="Report Schedule", icon="bi-calendar-check", columns=[("name", "Name"), ("report_type", "Report"), ("fmt", "Format"), ("frequency", "Frequency"), ("recipients", "Recipients"), ("is_active", "Active")], search_fields=["name", "recipients"], description="Scheduled email reports."),
    ]
)

urlpatterns = crud_urlpatterns(MODULES) + [
    path("builder/", builder, name="builder"),
    path("export/<str:report_type>/", export_view, name="export"),
    path("export/module/<str:app_label>/<str:slug>/", export_module_view, name="export_module"),
    path("schedules/<int:pk>/run/", schedule_run, name="schedule_run"),
]
