"""Web URLs and module registry for integrations."""

from apps.core.crud import crud_urlpatterns
from apps.core.registry import Module, register_modules

from .models import Integration, IntegrationLog, WebhookEndpoint

app_name = "integrations"

MODULES = register_modules(
    [
        Module(app_label="integrations", slug="integrations", model=Integration, label="Integration", icon="bi-plug", columns=[("name", "Name"), ("provider", "Provider"), ("category", "Category"), ("is_active", "Active"), ("status", "Status")], search_fields=["name", "provider"], description="Third-party integrations."),
        Module(app_label="integrations", slug="webhooks", model=WebhookEndpoint, label="Webhook", icon="bi-broadcast", columns=[("name", "Name"), ("url", "URL"), ("events", "Events"), ("is_active", "Active"), ("last_triggered_at", "Last triggered")], search_fields=["name", "url"]),
        Module(app_label="integrations", slug="logs", model=IntegrationLog, label="Integration Log", icon="bi-list-columns-reverse", read_only=True, columns=[("action", "Action"), ("status", "Status"), ("message", "Message"), ("created_at", "When")], search_fields=["action", "message"]),
    ]
)

urlpatterns = crud_urlpatterns(MODULES)
