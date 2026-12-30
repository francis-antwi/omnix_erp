"""Messaging models: chat rooms, memberships, messages and read receipts."""

from django.conf import settings
from django.db import models

from apps.core.models import TenantModel
from apps.core.validators import validate_file_size


class ChatRoom(TenantModel):
    """Direct or group conversation."""

    ROOM_TYPES = [("direct", "Direct"), ("group", "Group")]

    name = models.CharField(max_length=150, blank=True)
    room_type = models.CharField(max_length=10, choices=ROOM_TYPES, default="direct", db_index=True)
    members = models.ManyToManyField(settings.AUTH_USER_MODEL, through="RoomMembership", through_fields=("room", "user"), related_name="chat_rooms")

    class Meta(TenantModel.Meta):
        ordering = ["-updated_at"]

    def __str__(self):
        return self.name or f"Direct chat #{self.pk}"

    def display_name_for(self, user) -> str:
        """Return the group name, or the other member's name for direct chats."""
        if self.room_type == "group" and self.name:
            return self.name
        other = self.members.exclude(pk=user.pk).first()
        return (other.get_full_name() or other.email) if other else "Saved messages"


class RoomMembership(TenantModel):
    """Membership of a user in a chat room."""

    ROLE_CHOICES = [("member", "Member"), ("admin", "Admin")]

    room = models.ForeignKey(ChatRoom, on_delete=models.CASCADE, related_name="memberships")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="room_memberships")
    role = models.CharField(max_length=10, choices=ROLE_CHOICES, default="member")

    class Meta(TenantModel.Meta):
        ordering = ["id"]
        constraints = [models.UniqueConstraint(fields=["company", "room", "user"], name="uniq_room_member")]

    def __str__(self):
        return f"{self.user} in {self.room}"


class Message(TenantModel):
    """Chat message with optional file attachment."""

    room = models.ForeignKey(ChatRoom, on_delete=models.CASCADE, related_name="messages")
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="sent_messages")
    body = models.TextField(blank=True)
    attachment = models.FileField(upload_to="chat_attachments/", blank=True, null=True, validators=[validate_file_size])
    attachment_name = models.CharField(max_length=200, blank=True)
    edited_at = models.DateTimeField(null=True, blank=True)

    class Meta(TenantModel.Meta):
        ordering = ["created_at", "id"]
        indexes = [models.Index(fields=["room", "created_at"])]

    def __str__(self):
        return f"{self.sender}: {(self.body or '')[:40]}"


class MessageRead(TenantModel):
    """Read receipt: a user has read a message."""

    message = models.ForeignKey(Message, on_delete=models.CASCADE, related_name="reads")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="message_reads")
    read_at = models.DateTimeField(auto_now_add=True)

    class Meta(TenantModel.Meta):
        ordering = ["-read_at"]
        constraints = [models.UniqueConstraint(fields=["company", "message", "user"], name="uniq_message_read")]

    def __str__(self):
        return f"{self.user} read message {self.message_id}"
