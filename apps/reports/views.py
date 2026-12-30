"""Reports web views: builder page, report downloads, module exports and schedule actions."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.core.exceptions import ERPError
from apps.core.permissions import require_perm, user_has_perm

from . import services
from .models import ReportSchedule


@login_required
@require_perm("reports.view")
def builder(request):
    """Report builder page listing available reports and formats."""
    return render(request, "reports/builder.html", {"reports": services.available_reports()})


@login_required
@require_perm("reports.view")
def export_view(request, report_type):
    """Download a standard report as CSV, Excel or PDF."""
    fmt = request.GET.get("format", "pdf")
    try:
        return services.export_report(request.company, report_type, fmt)
    except ERPError as exc:
        messages.error(request, str(exc))
        return redirect("reports:builder")


@login_required
def export_module_view(request, app_label, slug):
    """Export a module's records (CSV, Excel or PDF)."""
    if not user_has_perm(request.user, f"{app_label}.view"):
        raise PermissionDenied("You do not have permission to export this module.")
    module = services.find_module(app_label, slug)
    if module is None:
        raise Http404("Module not found")
    fmt = request.GET.get("format", "csv")
    try:
        return services.export_module(request.company, module, fmt)
    except ERPError as exc:
        messages.error(request, str(exc))
        return redirect(module.url_list_name)


@login_required
@require_POST
@require_perm("reports.update")
def schedule_run(request, pk):
    """Run a scheduled report immediately."""
    schedule = get_object_or_404(ReportSchedule, pk=pk)
    try:
        services.run_schedule(schedule, force=True)
        messages.success(request, f"Report '{schedule.name}' generated and emailed.")
    except ERPError as exc:
        messages.error(request, str(exc))
    return redirect("reports_report-schedules_detail", pk=schedule.pk)
