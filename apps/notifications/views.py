"""Notification web views: list, mark read, preferences."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from . import services
from .models import Notification


@login_required
def notification_list(request):
    """In-app notification centre."""
    items = Notification.objects.filter(recipient=request.user).order_by("-created_at")[:100]
    preference = services.get_preference(request.user)
    return render(request, "notifications/list.html", {"notifications": items, "preference": preference})


@login_required
@require_POST
def notification_mark_read(request, pk):
    """Mark one notification read."""
    notification = Notification.objects.filter(recipient=request.user, pk=pk).first()
    if notification:
        notification.mark_read()
    return redirect("notifications:list")


@login_required
@require_POST
def notification_mark_all_read(request):
    """Mark all notifications of the current user read."""
    services.mark_all_read(request.user)
    messages.success(request, "All notifications marked as read.")
    return redirect("notifications:list")


@login_required
@require_POST
def notification_preferences(request):
    """Update channel preferences."""
    preference = services.get_preference(request.user)
    for field in ["in_app_enabled", "email_enabled", "sms_enabled", "whatsapp_enabled", "push_enabled"]:
        setattr(preference, field, request.POST.get(field) == "on")
    preference.save()
    messages.success(request, "Notification preferences saved.")
    return redirect("notifications:list")
