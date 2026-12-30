"""Core Celery tasks."""

from celery import shared_task


@shared_task(name="apps.core.tasks.ping")
def ping() -> str:
    """Health check task: returns 'pong' so Celery workers can be probed."""
    return "pong"
