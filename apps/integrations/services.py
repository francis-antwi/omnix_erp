"""Integration services: credential parsing, signed webhook dispatch and HMAC verification."""

import hashlib
import hmac
import json
import logging
import urllib.error
import urllib.request

from django.utils import timezone

from apps.core.exceptions import BusinessRuleError

from .models import Integration, IntegrationLog, WebhookEndpoint

logger = logging.getLogger(__name__)


def parse_credentials(integration: Integration) -> dict:
    """Parse the decrypted JSON credentials of an integration."""
    raw = (integration.credentials or "").strip()
    if not raw:
        return {}
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise BusinessRuleError(f"Credentials of integration '{integration.name}' are not valid JSON.") from exc
    return data if isinstance(data, dict) else {}


def sign_payload(secret: str, payload: bytes) -> str:
    """Return the hex HMAC-SHA256 signature of a raw payload."""
    return hmac.new((secret or "").encode(), payload, hashlib.sha256).hexdigest()


def verify_signature(secret: str, payload: bytes, signature: str) -> bool:
    """Constant-time verification of a webhook signature."""
    expected = sign_payload(secret, payload)
    return hmac.compare_digest(expected, signature or "")


def _send_webhook(endpoint: WebhookEndpoint, event: str, body: bytes) -> tuple[bool, str]:
    signature = sign_payload(endpoint.secret or "", body)
    request = urllib.request.Request(
        endpoint.url,
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "User-Agent": "Omnix-Webhook/1.0",
            "X-ERP-Event": event,
            "X-ERP-Signature": f"sha256={signature}",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:  # noqa: S310 - user configured webhook URL
            return 200 <= response.status < 300, f"HTTP {response.status}"
    except urllib.error.HTTPError as exc:
        return False, f"HTTP {exc.code}"
    except (OSError, TimeoutError, ValueError) as exc:
        return False, str(exc)[:280]


def dispatch_webhook_event(company, event: str, payload: dict) -> list[dict]:
    """Send a signed event to every subscribed active webhook of the company and log results."""
    results = []
    endpoints = WebhookEndpoint.all_objects.filter(company=company, is_active=True)
    body = json.dumps({"event": event, "sent_at": timezone.now().isoformat(), "data": payload}, default=str).encode()
    for endpoint in endpoints:
        if not endpoint.accepts(event):
            continue
        ok, message = _send_webhook(endpoint, event, body)
        IntegrationLog.all_objects.create(
            company=company,
            webhook=endpoint,
            action=f"webhook:{event}",
            status="success" if ok else "failed",
            message=message[:300],
        )
        if ok:
            endpoint.last_triggered_at = timezone.now()
            endpoint.save(update_fields=["last_triggered_at", "updated_at"])
        results.append({"endpoint": endpoint.pk, "name": endpoint.name, "success": ok, "message": message})
    return results


def test_webhook(endpoint: WebhookEndpoint) -> dict:
    """Send a test event to one endpoint (used by the API test action)."""
    results = dispatch_webhook_event(endpoint.company, "ping", {"message": "Test webhook from Omnix"})
    for result in results:
        if result["endpoint"] == endpoint.pk:
            return result
    # Inactive endpoint: send directly and log.
    body = json.dumps({"event": "ping", "sent_at": timezone.now().isoformat(), "data": {"message": "Test webhook from Omnix"}}).encode()
    ok, message = _send_webhook(endpoint, "ping", body)
    IntegrationLog.all_objects.create(company=endpoint.company, webhook=endpoint, action="webhook:ping", status="success" if ok else "failed", message=message[:300])
    return {"endpoint": endpoint.pk, "name": endpoint.name, "success": ok, "message": message}
