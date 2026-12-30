"""Signals: broadcast an event when a notification is created directly (e.g. in admin)."""

from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import Notification


@receiver(post_save, sender=Notification)
def notification_created(sender, instance, created, **kwargs):
    """Push a lightweight unread event to the recipient's WebSocket group."""
    if not created:
        return
    try:
        from .services import broadcast_user_event

        broadcast_user_event(instance.recipient_id, {"type": "notification", "id": instance.pk, "title": instance.title, "message": instance.message, "level": instance.level, "url": instance.action_url})
    except Exception:  # pragma: no cover
        pass
