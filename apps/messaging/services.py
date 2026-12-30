"""Messaging services: rooms, membership checks, messages, read receipts and broadcasts."""

import logging

from django.db import transaction
from django.utils import timezone

from apps.core.exceptions import BusinessRuleError

from .models import ChatRoom, Message, MessageRead, RoomMembership

logger = logging.getLogger(__name__)


def is_member(user, room_id) -> bool:
    """Return True when the user is a member of the room."""
    if not (user and user.is_authenticated):
        return False
    return RoomMembership.all_objects.filter(room_id=room_id, user=user).exists()


def broadcast_room_event(room_id, payload: dict) -> None:
    """Broadcast a chat event to the room's WebSocket group."""
    try:
        from asgiref.sync import async_to_sync
        from channels.layers import get_channel_layer

        layer = get_channel_layer()
        if layer is not None:
            async_to_sync(layer.group_send)(f"chat_{room_id}", {"type": "chat.message", "payload": payload})
    except Exception:  # pragma: no cover
        logger.exception("Chat broadcast failed")


@transaction.atomic
def get_or_create_direct_room(company, user_a, user_b) -> ChatRoom:
    """Return the direct room between two users of the same company, creating it if needed."""
    if user_a.pk == user_b.pk:
        raise BusinessRuleError("You cannot open a direct chat with yourself.")
    if user_a.company_id != company.pk or user_b.company_id != company.pk:
        raise BusinessRuleError("Both users must belong to the active company.")
    existing = (
        ChatRoom.all_objects.filter(company=company, room_type="direct", members=user_a)
        .filter(members=user_b)
        .distinct()
        .first()
    )
    if existing:
        return existing
    room = ChatRoom.all_objects.create(company=company, room_type="direct", created_by=user_a)
    RoomMembership.all_objects.create(company=company, room=room, user=user_a)
    RoomMembership.all_objects.create(company=company, room=room, user=user_b)
    return room


@transaction.atomic
def create_group_room(company, name: str, users, creator) -> ChatRoom:
    """Create a group chat including the creator and the given users."""
    if not (name or "").strip():
        raise BusinessRuleError("A group name is required.")
    if creator.company_id != company.pk:
        raise BusinessRuleError("Creator must belong to the active company.")
    room = ChatRoom.all_objects.create(company=company, name=name.strip()[:150], room_type="group", created_by=creator)
    RoomMembership.all_objects.create(company=company, room=room, user=creator, role="admin")
    for user in users:
        if user.pk == creator.pk:
            continue
        if user.company_id != company.pk:
            raise BusinessRuleError("All group members must belong to the active company.")
        RoomMembership.all_objects.get_or_create(company=company, room=room, user=user, defaults={"role": "member"})
    return room


@transaction.atomic
def add_member(room: ChatRoom, user, added_by=None) -> RoomMembership:
    """Add a company user to a room."""
    if user.company_id != room.company_id:
        raise BusinessRuleError("User belongs to a different company.")
    if room.room_type == "direct":
        raise BusinessRuleError("Members cannot be added to a direct chat.")
    membership, _ = RoomMembership.all_objects.get_or_create(company=room.company, room=room, user=user, defaults={"role": "member"})
    return membership


@transaction.atomic
def send_message(room: ChatRoom, sender, body: str = "", attachment=None) -> Message:
    """Send a message (text and/or attachment) and broadcast it to room members."""
    if not RoomMembership.all_objects.filter(room=room, user=sender).exists():
        raise BusinessRuleError("You are not a member of this chat room.")
    body = (body or "").strip()
    if not body and attachment is None:
        raise BusinessRuleError("Write a message or attach a file.")
    message = Message.all_objects.create(
        company=room.company,
        room=room,
        sender=sender,
        body=body,
        attachment=attachment,
        attachment_name=getattr(attachment, "name", "")[:200] if attachment is not None else "",
        created_by=sender,
    )
    ChatRoom.all_objects.filter(pk=room.pk).update(updated_at=timezone.now())
    try:
        attachment_url = message.attachment.url if message.attachment else ""
    except Exception:
        attachment_url = ""
    broadcast_room_event(
        room.pk,
        {
            "type": "message",
            "id": message.pk,
            "room_id": room.pk,
            "body": message.body,
            "sender_id": sender.pk,
            "sender_name": sender.get_full_name() or sender.email,
            "attachment_url": attachment_url,
            "attachment_name": message.attachment_name,
            "created_at": message.created_at.isoformat(),
        },
    )
    return message


def mark_room_read(room: ChatRoom, user) -> int:
    """Create read receipts for all unread messages of other members; returns the count."""
    unread = Message.all_objects.filter(room=room, company=room.company).exclude(sender=user).exclude(reads__user=user)
    receipts = [MessageRead(company=room.company, message=message, user=user) for message in unread]
    if receipts:
        MessageRead.all_objects.bulk_create(receipts, ignore_conflicts=True)
    return len(receipts)


def unread_count(room, user) -> int:
    """Count messages in a room not yet read by the user."""
    return Message.all_objects.filter(room=room, company=room.company).exclude(sender=user).exclude(reads__user=user).count()


def rooms_for_user(company, user):
    """Return chat rooms of the user ordered by latest activity."""
    return ChatRoom.all_objects.filter(company=company, members=user).distinct().order_by("-updated_at")


def room_last_message(room):
    """Return the latest message of a room or None."""
    return Message.all_objects.filter(room=room).order_by("-created_at", "-id").first()
