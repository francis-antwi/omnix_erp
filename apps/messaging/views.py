"""Messaging web view: chat workspace (rooms, WebSocket chat, typing, receipts)."""

from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from apps.core.permissions import require_perm

from . import services


@login_required
@require_perm("messaging.view")
def chat(request):
    """Render the chat workspace."""
    rooms = services.rooms_for_user(request.company, request.user) if request.company else []
    from apps.accounts.models import User

    contacts = User.objects.filter(company=request.company, is_active=True).exclude(pk=request.user.pk) if request.company else []
    return render(request, "messaging/chat.html", {"rooms": rooms, "contacts": contacts})
