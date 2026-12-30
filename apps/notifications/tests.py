"""Notification tests: channels, providers, permissions, read state and WebSocket delivery."""

import os
from unittest import mock

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from channels.testing import WebsocketCommunicator
from django.core.cache import cache
from django.test import TestCase

from apps.accounts.models import Role, User
from apps.company.models import Company
from apps.notifications import services
from apps.notifications.models import Notification, NotificationLog


class NotificationTests(TestCase):
    """Notification service behaviour."""

    def setUp(self):
        cache.clear()
        self.company = Company.objects.create(name="Notify Co")
        Role.ensure_defaults()
        self.user = User.objects.create_user(email="user@notify.test", password="Str0ngPass!234", first_name="Notify", company=self.company, role=Role.get_default("inventory-manager"), phone="+15550001")
        self.other = User.objects.create_user(email="other@notify.test", password="Str0ngPass!234", first_name="Other", company=self.company, role=Role.get_default("employee"))

    def test_notify_creates_in_app_notification(self):
        notification = services.notify(self.user, "Hello", "World")
        self.assertFalse(notification.is_read)
        self.assertEqual(services.unread_count(self.user), 1)
        notification.mark_read()
        self.assertTrue(notification.is_read)
        self.assertIsNotNone(notification.read_at)

    @mock.patch.dict(os.environ, {"SMS_PROVIDER": ""}, clear=False)
    def test_multi_channel_delivery_with_console_providers(self):
        preference = services.get_preference(self.user)
        preference.sms_enabled = True
        preference.save()
        services.notify(self.user, "Alert", "Stock is low", channels=["in_app", "email", "sms", "push"], category="inventory")
        logs = NotificationLog.all_objects.filter(notification__recipient=self.user)
        self.assertEqual({log.channel for log in logs}, {"email", "sms", "push"})
        self.assertTrue(all(log.status == "sent" for log in logs))
        sms_outbox = cache.get("erp_outbox:sms")
        self.assertTrue(sms_outbox and sms_outbox[-1]["recipient"] == "+15550001")

    def test_preference_blocks_channel(self):
        preference = services.get_preference(self.user)
        preference.sms_enabled = False
        preference.save()
        services.notify(self.user, "Alert", "No SMS please", channels=["in_app", "sms"])
        self.assertFalse(NotificationLog.all_objects.filter(notification__recipient=self.user, channel="sms").exists())

    def test_notify_users_with_perm(self):
        count = services.notify_users_with_perm(self.company, "inventory.view", "Low stock", "Reorder now")
        # inventory-manager and employee (projects/reports only?) - only inventory-manager has inventory.view
        self.assertEqual(count, 1)
        self.assertEqual(Notification.all_objects.filter(recipient=self.user).count(), 1)
        self.assertEqual(Notification.all_objects.filter(recipient=self.other).count(), 0)

    def test_mark_all_read(self):
        services.notify(self.user, "One", "1")
        services.notify(self.user, "Two", "2")
        self.assertEqual(services.mark_all_read(self.user), 2)
        self.assertEqual(services.unread_count(self.user), 0)


class NotificationConsumerTests(TestCase):
    """WebSocket consumer: rejects anonymous users and forwards notifications."""

    def setUp(self):
        from apps.notifications.consumers import NotificationConsumer

        self.consumer = NotificationConsumer
        self.company = Company.objects.create(name="Socket Co")
        self.user = User.objects.create_user(email="socket@notify.test", password="Str0ngPass!234", first_name="Sock", company=self.company)

    def test_anonymous_connection_is_rejected(self):
        from django.contrib.auth.models import AnonymousUser

        async def scenario():
            communicator = WebsocketCommunicator(self.consumer.as_asgi(), "/ws/notifications/")
            communicator.scope["user"] = AnonymousUser()
            connected, _ = await communicator.connect()
            return connected

        self.assertFalse(async_to_sync(scenario)())

    def test_authenticated_user_receives_notification(self):
        async def scenario():
            communicator = WebsocketCommunicator(self.consumer.as_asgi(), "/ws/notifications/")
            communicator.scope["user"] = self.user
            connected, _ = await communicator.connect()
            assert connected
            hello = await communicator.receive_json_from()
            assert hello == {"type": "connected", "user_id": self.user.pk}
            layer = get_channel_layer()
            await layer.group_send(f"user_{self.user.pk}", {"type": "notify_message", "payload": {"type": "notification", "title": "Ping"}})
            event = await communicator.receive_json_from()
            await communicator.disconnect()
            return event

        event = async_to_sync(scenario)()
        self.assertEqual(event, {"type": "notification", "title": "Ping"})


class ArkeselSMSProviderTests(TestCase):
    """Arkesel SMS adapter: sends the right URL, api-key header and JSON body."""

    def test_send_posts_expected_request(self):
        import json
        import os
        from unittest import mock

        from apps.notifications.providers import ArkeselSMSProvider

        env = {"ARKESEL_API_KEY": "test-key", "SMS_SENDER_ID": "OMNIX"}
        with mock.patch.dict(os.environ, env), mock.patch("apps.notifications.providers.urllib.request.urlopen") as urlopen:
            urlopen.return_value.__enter__.return_value.status = 200
            result = ArkeselSMSProvider().send("233200000000", "Hello")

        request = urlopen.call_args.args[0]
        self.assertEqual(request.full_url, "https://sms.arkesel.com/api/v2/sms/send")
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(request.get_header("Api-key"), "test-key")
        self.assertEqual(
            json.loads(request.data),
            {"sender": "OMNIX", "message": "Hello", "recipients": ["233200000000"]},
        )
        self.assertEqual(result.status, "sent")
