"""Notification provider adapters.

Each adapter implements ``send(recipient, message, **kwargs)`` and returns a
``DeliveryResult``. Console adapters (default in development) log the message
and keep it in the cache outbox so tests and local setups can inspect it.
Production adapters call real HTTP APIs when their environment variables are set.
"""

import json
import logging
import urllib.request
from abc import ABC, abstractmethod
from dataclasses import dataclass

from django.conf import settings
from django.core.cache import cache
from django.core.mail import send_mail

logger = logging.getLogger(__name__)


class ProviderNotConfigured(Exception):
    """Raised when a provider needs credentials that are not set."""


@dataclass
class DeliveryResult:
    """Outcome of one provider send call."""

    status: str = "sent"
    provider: str = ""
    error: str = ""


class BaseProvider(ABC):
    """Interface every notification channel adapter implements."""

    name = "base"

    @abstractmethod
    def send(self, recipient: str, message: str, **kwargs) -> DeliveryResult:
        """Deliver a message and return the result."""

    def _outbox(self, channel: str, recipient: str, message: str, **kwargs) -> None:
        key = f"erp_outbox:{channel}"
        items = cache.get(key) or []
        items.append({"recipient": recipient, "message": message, **{k: str(v) for k, v in kwargs.items() if k in {"subject", "user_id"}}})
        cache.set(key, items[-100:], 3600)


class ConsoleEmailProvider(BaseProvider):
    """Email via the configured Django email backend."""

    name = "django-email"

    def send(self, recipient, message, **kwargs):
        subject = kwargs.get("subject") or "ERP notification"
        send_mail(subject, message, settings.DEFAULT_FROM_EMAIL, [recipient], fail_silently=False)
        return DeliveryResult("sent", self.name)


class ConsoleSMSProvider(BaseProvider):
    """Development SMS adapter: records the message in the cache outbox."""

    name = "console-sms"

    def send(self, recipient, message, **kwargs):
        self._outbox("sms", recipient, message, **kwargs)
        logger.info("SMS to %s: %s", recipient, message)
        return DeliveryResult("sent", self.name)


class HttpSMSProvider(BaseProvider):
    """Generic HTTP SMS gateway adapter (set SMS_GATEWAY_URL and SMS_API_KEY)."""

    name = "http-sms"

    def send(self, recipient, message, **kwargs):
        import os

        url = os.environ.get("SMS_GATEWAY_URL", "")
        api_key = os.environ.get("SMS_API_KEY", "")
        if not url:
            raise ProviderNotConfigured("SMS_GATEWAY_URL is not set.")
        payload = json.dumps({"to": recipient, "message": message, "sender": os.environ.get("SMS_SENDER_ID", "")}).encode()
        request = urllib.request.Request(url, data=payload, method="POST", headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"})
        with urllib.request.urlopen(request, timeout=10) as response:  # noqa: S310 - operator configured URL
            if response.status >= 400:
                raise ProviderNotConfigured(f"SMS gateway returned HTTP {response.status}")
        return DeliveryResult("sent", self.name)


class ArkeselSMSProvider(BaseProvider):
    """Arkesel SMS adapter (set ARKESEL_API_KEY and SMS_SENDER_ID)."""

    name = "arkesel-sms"
    url = "https://sms.arkesel.com/api/v2/sms/send"

    def send(self, recipient, message, **kwargs):
        import os

        api_key = os.environ.get("ARKESEL_API_KEY", "")
        sender = os.environ.get("SMS_SENDER_ID", "")
        if not api_key:
            raise ProviderNotConfigured("ARKESEL_API_KEY is not set.")
        if not sender:
            raise ProviderNotConfigured("SMS_SENDER_ID is not set.")
        payload = json.dumps({"sender": sender, "message": message, "recipients": [recipient]}).encode()
        request = urllib.request.Request(self.url, data=payload, method="POST", headers={"Content-Type": "application/json", "api-key": api_key})
        with urllib.request.urlopen(request, timeout=10) as response:  # noqa: S310 - fixed HTTPS URL
            if response.status >= 400:
                raise ProviderNotConfigured(f"Arkesel returned HTTP {response.status}")
        return DeliveryResult("sent", self.name)


class ConsoleWhatsAppProvider(BaseProvider):
    """Development WhatsApp adapter: records the message in the cache outbox."""

    name = "console-whatsapp"

    def send(self, recipient, message, **kwargs):
        self._outbox("whatsapp", recipient, message, **kwargs)
        logger.info("WhatsApp to %s: %s", recipient, message)
        return DeliveryResult("sent", self.name)


class MetaWhatsAppProvider(BaseProvider):
    """WhatsApp Cloud API adapter (set WHATSAPP_TOKEN and WHATSAPP_PHONE_NUMBER_ID)."""

    name = "meta-whatsapp"

    def send(self, recipient, message, **kwargs):
        import os

        token = os.environ.get("WHATSAPP_TOKEN", "")
        phone_id = os.environ.get("WHATSAPP_PHONE_NUMBER_ID", "")
        if not token or not phone_id:
            raise ProviderNotConfigured("WHATSAPP_TOKEN or WHATSAPP_PHONE_NUMBER_ID is not set.")
        url = f"https://graph.facebook.com/v20.0/{phone_id}/messages"
        payload = json.dumps({"messaging_product": "whatsapp", "to": recipient, "type": "text", "text": {"body": message}}).encode()
        request = urllib.request.Request(url, data=payload, method="POST", headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"})
        with urllib.request.urlopen(request, timeout=10) as response:  # noqa: S310 - fixed vendor API URL
            if response.status >= 400:
                raise ProviderNotConfigured(f"WhatsApp API returned HTTP {response.status}")
        return DeliveryResult("sent", self.name)


class PushProvider(BaseProvider):
    """In-browser push through the Django Channels notification WebSocket group."""

    name = "channels-websocket"

    def send(self, recipient, message, **kwargs):
        from asgiref.sync import async_to_sync
        from channels.layers import get_channel_layer

        user_id = kwargs.get("user_id") or recipient
        layer = get_channel_layer()
        if layer is None:
            raise ProviderNotConfigured("No channel layer configured.")
        async_to_sync(layer.group_send)(
            f"user_{user_id}",
            {
                "type": "notify.message",
                "payload": {
                    "type": "push",
                    "title": kwargs.get("subject") or "ERP notification",
                    "message": message,
                    "url": kwargs.get("action_url", ""),
                },
            },
        )
        return DeliveryResult("sent", self.name)


def get_provider(channel: str) -> BaseProvider:
    """Return the configured provider adapter for a channel."""
    import os

    if channel == "email":
        return ConsoleEmailProvider()
    if channel == "sms":
        provider = os.environ.get("SMS_PROVIDER")
        if provider == "arkesel":
            return ArkeselSMSProvider()
        return HttpSMSProvider() if provider == "http" else ConsoleSMSProvider()
    if channel == "whatsapp":
        return MetaWhatsAppProvider() if os.environ.get("WHATSAPP_TOKEN") else ConsoleWhatsAppProvider()
    if channel == "push":
        return PushProvider()
    raise ProviderNotConfigured(f"Unknown notification channel: {channel}")
