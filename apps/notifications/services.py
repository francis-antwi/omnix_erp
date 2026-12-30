"""Notification services: create notifications, deliver channels and broadcast over Channels."""

import logging

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from apps.core.permissions import user_has_perm

from .models import Notification, NotificationLog, NotificationPreference
from .providers import ProviderNotConfigured, get_provider

logger = logging.getLogger(__name__)


def get_preference(user) -> NotificationPreference:
    """Return (creating defaults if needed) the notification preference of a user."""
    preference, _ = NotificationPreference.objects.get_or_create(user=user)
    return preference


def broadcast_user_event(user_id, payload: dict) -> None:
    """Send a payload to the user's WebSocket group (failures are logged, never raised)."""
    try:
        from asgiref.sync import async_to_sync
        from channels.layers import get_channel_layer

        layer = get_channel_layer()
        if layer is not None:
            async_to_sync(layer.group_send)(f"user_{user_id}", {"type": "notify.message", "payload": payload})
    except Exception:  # pragma: no cover - channel layer outages must not break business flows
        logger.exception("Failed to broadcast notification event")


@transaction.atomic
def deliver_log(log: NotificationLog) -> NotificationLog:
    """Deliver one queued notification log through its channel provider."""
    if log.status == "sent":
        return log
    try:
        provider = get_provider(log.channel)
        result = provider.send(log.recipient, log.message, subject=log.subject, user_id=log.metadata.get("user_id") if isinstance(log.metadata, dict) else None, action_url=log.metadata.get("action_url", "") if isinstance(log.metadata, dict) else "")
        log.status = result.status
        log.provider = result.provider
        log.error = result.error[:300]
    except ProviderNotConfigured as exc:
        log.status = "failed"
        log.error = str(exc)[:300]
    except Exception as exc:  # pragma: no cover - network failures
        logger.exception("Notification delivery failed")
        log.status = "failed"
        log.error = str(exc)[:300]
    log.sent_at = timezone.now()
    log.save(update_fields=["status", "provider", "error", "sent_at", "updated_at"])
    return log


def _address_for(user, channel: str) -> str:
    if channel == "email":
        return user.email
    if channel in {"sms", "whatsapp"}:
        return user.phone or user.email
    return str(user.pk)


def notify(user, title: str, message: str, level: str = "info", category: str = "general", action_url: str = "", channels=None, metadata: dict | None = None, company=None) -> Notification:
    """Create an in-app notification and deliver it through requested extra channels."""
    company = company or getattr(user, "company", None)
    if company is None:
        raise ValueError("Notifications need a company.")
    notification = Notification.all_objects.create(
        company=company,
        recipient=user,
        title=title[:180],
        message=message,
        level=level,
        category=category or "general",
        action_url=(action_url or "")[:300],
        metadata=metadata or {},
    )
    preference = get_preference(user)
    requested = list(channels) if channels else []
    for channel in requested:
        if channel == "in_app":
            continue
        if not preference.allows(channel):
            continue
        log = NotificationLog.all_objects.create(
            company=company,
            notification=notification,
            channel=channel,
            recipient=_address_for(user, channel),
            subject=title[:200],
            message=message,
            status="queued",
            metadata={"user_id": user.pk, "action_url": action_url or ""},
        )
        deliver_log(log)
    # The post_save signal broadcasts the created notification to the recipient's WebSocket group.
    return notification


def notify_users_with_perm(company, perm: str, title: str, message: str, level: str = "info", category: str = "general", action_url: str = "", channels=None) -> int:
    """Notify every active user of a company whose role grants a permission."""
    User = get_user_model()
    count = 0
    for user in User.objects.filter(company=company, is_active=True).select_related("role"):
        if user_has_perm(user, perm):
            notify(user, title, message, level=level, category=category, action_url=action_url, channels=channels, company=company)
            count += 1
    return count


def unread_count(user) -> int:
    """Return the number of unread notifications for a user."""
    return Notification.all_objects.filter(recipient=user, is_read=False).count()


def mark_all_read(user) -> int:
    """Mark all notifications of a user as read."""
    return Notification.all_objects.filter(recipient=user, is_read=False).update(is_read=True, read_at=timezone.now(), updated_at=timezone.now())
