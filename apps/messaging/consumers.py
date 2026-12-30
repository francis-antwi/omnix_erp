"""WebSocket consumer for chat rooms: messages, typing indicators and read receipts."""

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer


def _member(user, room_id):
    from .services import is_member

    return is_member(user, room_id)


def _send(room_id, user, body):
    from .models import ChatRoom
    from .services import send_message

    room = ChatRoom.all_objects.filter(pk=room_id).first()
    if room is None:
        return None
    return send_message(room, user, body)


def _read(room_id, user):
    from .models import ChatRoom
    from .services import mark_room_read

    room = ChatRoom.all_objects.filter(pk=room_id).first()
    return mark_room_read(room, user) if room else 0


class ChatConsumer(AsyncJsonWebsocketConsumer):
    """Real-time chat for one room. Clients send {"type": "message"|"typing"|"read", ...}."""

    async def connect(self):
        user = self.scope.get("user")
        if user is None or not user.is_authenticated:
            await self.close()
            return
        self.room_id = int(self.scope["url_route"]["kwargs"]["room_id"])
        if not await database_sync_to_async(_member)(user, self.room_id):
            await self.close()
            return
        self.group_name = f"chat_{self.room_id}"
        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()

    async def disconnect(self, code):
        group_name = getattr(self, "group_name", None)
        if group_name:
            await self.channel_layer.group_discard(group_name, self.channel_name)

    async def receive_json(self, content, **kwargs):
        user = self.scope["user"]
        event_type = content.get("type")
        display_name = user.get_full_name() or user.email
        if event_type == "message":
            body = (content.get("body") or "").strip()
            if not body:
                return
            try:
                await database_sync_to_async(_send)(self.room_id, user, body)
            except Exception as exc:
                await self.send_json({"type": "error", "detail": str(exc)})
        elif event_type == "typing":
            await self.channel_layer.group_send(
                self.group_name,
                {"type": "chat.message", "payload": {"type": "typing", "user_id": user.pk, "user": display_name, "is_typing": bool(content.get("is_typing", True))}},
            )
        elif event_type == "read":
            count = await database_sync_to_async(_read)(self.room_id, user)
            await self.channel_layer.group_send(
                self.group_name,
                {"type": "chat.message", "payload": {"type": "read", "user_id": user.pk, "user": display_name, "count": count}},
            )

    async def chat_message(self, event):
        """Forward room broadcasts to the client."""
        await self.send_json(event.get("payload", {}))
