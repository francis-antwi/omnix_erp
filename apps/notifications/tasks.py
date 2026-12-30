"""Notification background tasks."""

from celery import shared_task

from .models import NotificationLog
from .services import deliver_log


@shared_task(name="apps.notifications.tasks.deliver_queued")
def deliver_queued() -> int:
    """Retry notification logs that are still queued (for example after a provider outage)."""
    delivered = 0
    for log in NotificationLog.all_objects.filter(status="queued").order_by("id")[:100]:
        deliver_log(log)
        delivered += 1
    return delivered
