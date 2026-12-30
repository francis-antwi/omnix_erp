"""Celery task that generates and emails due scheduled reports."""

import logging

from celery import shared_task
from django.utils import timezone

from .models import ReportSchedule
from .services import run_schedule

logger = logging.getLogger(__name__)


@shared_task(name="apps.reports.tasks.run_due_schedules")
def run_due_schedules() -> int:
    """Run every active report schedule whose next_run is in the past."""
    processed = 0
    due = ReportSchedule.all_objects.filter(is_active=True, next_run__lte=timezone.now())
    for schedule in due:
        try:
            run_schedule(schedule)
            processed += 1
        except Exception:
            logger.exception("Scheduled report %s failed", schedule.pk)
    return processed
