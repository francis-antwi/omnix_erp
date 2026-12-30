"""Development settings: debug on, console email, local static files."""

from .base import *  # noqa: F401,F403

DEBUG = True
ALLOWED_HOSTS = ["*"]

# Keep tasks synchronous in development unless a broker is configured.
if not CELERY_BROKER_URL or CELERY_BROKER_URL == "memory://":  # noqa: F405
    CELERY_TASK_ALWAYS_EAGER = True
    CELERY_TASK_EAGER_PROPAGATES = True

EMAIL_BACKEND = env("EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")  # noqa: F405
INTERNAL_IPS = ["127.0.0.1"]
