"""Messaging tests: direct and group rooms, membership, read receipts, unread counts and WebSocket chat."""

from asgiref.sync import async_to_sync
from channels.testing import WebsocketCommunicator
from django.contrib.auth.models import AnonymousUser
from django.test import TestCase, TransactionTestCase

from apps.accounts.models import User
from apps.company.models import Company
from apps.core.exceptions import BusinessRuleError
from apps.messaging import services
from apps.messaging.models import ChatRoom, Message


class MessagingTests(TestCase):
    """Messaging service behaviour."""

    def setUp(self):
        self.company = Company.objects.create(name="Chat Co")
        self.alice = User.objects.create_user(email="alice@chat.test", password="Str0ngPass!234", first_name="Alice", company=self.company)
        self.bob = User.objects.create_user(email="bob@chat.test", password="Str0ngPass!234", first_name="Bob", company=self.company)
        self.carol = User.objects.create_user(email="carol@chat.test", password="Str0ngPass!234", first_name="Carol", company=self.company)

    def test_direct_room_is_deduplicated(self):
        first = services.get_or_create_direct_room(self.company, self.alice, self.bob)
        second = services.get_or_create_direct_room(self.company, self.bob, self.alice)
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(first.members.count(), 2)
        self.assertEqual(first.display_name_for(self.alice), "Bob")
        with self.assertRaises(BusinessRuleError):
            services.get_or_create_direct_room(self.company, self.alice, self.alice)

    def test_group_room_and_add_member(self):
        room = services.create_group_room(self.company, "Project Team", [self.bob], self.alice)
        self.assertEqual(room.room_type, "group")
        self.assertEqual(room.members.count(), 2)
        services.add_member(room, self.carol, self.alice)
        self.assertEqual(room.members.count(), 3)

    def test_only_members_can_send(self):
        room = services.create_group_room(self.company, "Secret", [self.bob], self.alice)
        with self.assertRaises(BusinessRuleError):
            services.send_message(room, self.carol, "Let me in")
        message = services.send_message(room, self.alice, "Hello team")
        self.assertEqual(message.body, "Hello team")
        with self.assertRaises(BusinessRuleError):
            services.send_message(room, self.alice, "   ")

    def test_unread_and_read_receipts(self):
        room = services.get_or_create_direct_room(self.company, self.alice, self.bob)
        services.send_message(room, self.alice, "First")
        services.send_message(room, self.alice, "Second")
        self.assertEqual(services.unread_count(room, self.bob), 2)
        self.assertEqual(services.unread_count(room, self.alice), 0)
        marked = services.mark_room_read(room, self.bob)
        self.assertEqual(marked, 2)
        self.assertEqual(services.unread_count(room, self.bob), 0)
        message = Message.all_objects.filter(room=room).first()
        self.assertTrue(Message.all_objects.get(pk=message.pk).reads.filter(user=self.bob).exists())
        # Sending again increases the unread count.
        services.send_message(room, self.alice, "Third")
        self.assertEqual(services.unread_count(room, self.bob), 1)

    def test_rooms_for_user(self):
        services.get_or_create_direct_room(self.company, self.alice, self.bob)
        services.create_group_room(self.company, "Ops", [self.carol], self.bob)
        self.assertEqual(services.rooms_for_user(self.company, self.alice).count(), 1)
        self.assertEqual(services.rooms_for_user(self.company, self.bob).count(), 2)
        self.assertEqual(ChatRoom.all_objects.filter(company=self.company).count(), 2)


class ChatConsumerTests(TransactionTestCase):
    """WebSocket chat: access control, sending messages, typing and read events."""

    def setUp(self):
        from apps.messaging.consumers import ChatConsumer

        self.consumer = ChatConsumer
        self.company = Company.objects.create(name="Socket Chat Co")
        self.alice = User.objects.create_user(email="ws-alice@chat.test", password="Str0ngPass!234", first_name="Alice", company=self.company)
        self.bob = User.objects.create_user(email="ws-bob@chat.test", password="Str0ngPass!234", first_name="Bob", company=self.company)
        self.carol = User.objects.create_user(email="ws-carol@chat.test", password="Str0ngPass!234", first_name="Carol", company=self.company)
        self.room = services.create_group_room(self.company, "Socket Room", [self.bob], self.alice)

    def _connect(self, user):
        communicator = WebsocketCommunicator(self.consumer.as_asgi(), f"/ws/chat/{self.room.pk}/")
        communicator.scope["user"] = user
        communicator.scope["url_route"] = {"kwargs": {"room_id": self.room.pk}}
        return communicator

    def test_anonymous_and_non_member_are_rejected(self):
        async def anonymous():
            connected, _ = await self._connect(AnonymousUser()).connect()
            return connected

        async def outsider():
            connected, _ = await self._connect(self.carol).connect()
            return connected

        self.assertFalse(async_to_sync(anonymous)())
        self.assertFalse(async_to_sync(outsider)())

    def test_member_can_send_message_typing_and_read_events(self):
        async def scenario():
            communicator = self._connect(self.alice)
            connected, _ = await communicator.connect()
            assert connected
            await communicator.send_json_to({"type": "typing", "is_typing": True})
            typing = await communicator.receive_json_from()
            await communicator.send_json_to({"type": "message", "body": ""})
            await communicator.send_json_to({"type": "message", "body": "Hello over WebSocket"})
            message = await communicator.receive_json_from()
            await communicator.send_json_to({"type": "read"})
            read = await communicator.receive_json_from()
            await communicator.disconnect()
            return typing, message, read

        typing, message, read = async_to_sync(scenario)()
        self.assertEqual(typing["type"], "typing")
        self.assertTrue(typing["is_typing"])
        self.assertEqual(message["type"], "message")
        self.assertEqual(message["body"], "Hello over WebSocket")
        self.assertEqual(message["sender_id"], self.alice.pk)
        self.assertEqual(read["type"], "read")
        self.assertEqual(Message.all_objects.filter(room=self.room, body="Hello over WebSocket").count(), 1)
