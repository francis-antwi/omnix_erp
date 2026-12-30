"""Celery application for background jobs and scheduled tasks."""

from pathlib import Path

from celery import Celery

from .env import load_dotenv

# Load .env before Django settings are resolved, so DJANGO_SETTINGS_MODULE is honoured.
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

app = Celery("erp")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()

app.conf.beat_schedule = {
    "core-ping": {
        "task": "apps.core.tasks.ping",
        "schedule": 300.0,
    },
    "inventory-low-stock-alerts": {
        "task": "apps.inventory.tasks.check_low_stock",
        "schedule": 3600.0,
    },
    "reports-scheduled-exports": {
        "task": "apps.reports.tasks.run_due_schedules",
        "schedule": 600.0,
    },
    "notifications-deliver-queued": {
        "task": "apps.notifications.tasks.deliver_queued",
        "schedule": 60.0,
    },
}


@app.task(bind=True, ignore_result=True)
def debug_task(self):  # pragma: no cover - operational helper
    """Log the current Celery request for debugging."""
    print(f"Celery request: {self.request!r}")
