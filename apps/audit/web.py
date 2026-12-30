"""Web URLs for audit logs."""

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import render
from django.urls import path

from apps.core.permissions import user_has_perm

from .models import ActivityLog

app_name = "audit"


@login_required
def activity_list(request):
    """Read-only activity log page."""
    if not user_has_perm(request.user, "audit.view"):
        raise PermissionDenied("You do not have permission to view audit logs.")
    logs = ActivityLog.objects.select_related("user").order_by("-created_at")
    query = (request.GET.get("q") or "").strip()
    if query:
        logs = logs.filter(path__icontains=query) | logs.filter(object_repr__icontains=query)
    return render(request, "audit/activity_list.html", {"logs": logs[:200], "query": query})


urlpatterns = [path("activity/", activity_list, name="audit_activity_list")]
