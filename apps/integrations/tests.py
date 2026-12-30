"""Integration tests: encrypted credentials, webhook signing and dispatch."""

import json
from unittest import mock

from django.test import TestCase

from apps.company.models import Company
from apps.integrations import services
from apps.integrations.models import Integration, IntegrationLog, WebhookEndpoint


class IntegrationTests(TestCase):
    """Integration service behaviour."""

    def setUp(self):
        self.company = Company.objects.create(name="Integrations Co")

    def test_credentials_are_encrypted_at_rest_and_parsed(self):
        from django.db import connection

        integration = Integration.all_objects.create(company=self.company, name="SMS", provider="sms", credentials=json.dumps({"api_key": "secret-key"}), is_active=True)
        with connection.cursor() as cursor:
            cursor.execute("SELECT credentials FROM integrations_integration WHERE id = %s", [integration.pk])
            raw_value = cursor.fetchone()[0]
        self.assertNotIn("secret-key", raw_value)
        self.assertNotIn("api_key", raw_value)
        self.assertEqual(services.parse_credentials(integration), {"api_key": "secret-key"})

    def test_sign_and_verify(self):
        body = b'{"event":"invoice.posted"}'
        signature = services.sign_payload("topsecret", body)
        self.assertTrue(services.verify_signature("topsecret", body, signature))
        self.assertFalse(services.verify_signature("wrong", body, signature))

    def test_dispatch_webhook_success_and_filtering(self):
        endpoint = WebhookEndpoint.all_objects.create(company=self.company, name="CRM", url="https://hooks.example.test/erp", secret="s3cret", events="invoice.posted")
        other = WebhookEndpoint.all_objects.create(company=self.company, name="Other", url="https://hooks.example.test/other", secret="x", events="ticket.created")
        response = mock.MagicMock()
        response.status = 200
        response.__enter__.return_value = response
        with mock.patch("urllib.request.urlopen", return_value=response) as mocked:
            results = services.dispatch_webhook_event(self.company, "invoice.posted", {"number": "INV-00001"})
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["endpoint"], endpoint.pk)
        self.assertTrue(results[0]["success"])
        request = mocked.call_args[0][0]
        self.assertEqual(request.get_header("X-erp-event"), "invoice.posted")
        self.assertTrue(request.get_header("X-erp-signature").startswith("sha256="))
        self.assertEqual(IntegrationLog.all_objects.filter(webhook=endpoint, status="success").count(), 1)
        self.assertEqual(IntegrationLog.all_objects.filter(webhook=other).count(), 0)

    def test_dispatch_webhook_failure_logged(self):
        endpoint = WebhookEndpoint.all_objects.create(company=self.company, name="Broken", url="https://hooks.example.test/broken", secret="x")
        with mock.patch("urllib.request.urlopen", side_effect=OSError("connection refused")):
            results = services.dispatch_webhook_event(self.company, "ping", {})
        self.assertFalse(results[0]["success"])
        self.assertEqual(IntegrationLog.all_objects.filter(webhook=endpoint, status="failed").count(), 1)
