"""Admin configuration for messaging."""

from django.contrib import admin

from .models import ChatRoom, Message, MessageRead, RoomMembership


class RoomMembershipInline(admin.TabularInline):
    model = RoomMembership
    extra = 0


@admin.register(ChatRoom)
class ChatRoomAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "room_type", "company", "created_at")
    list_filter = ("room_type", "company")
    inlines = [RoomMembershipInline]


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ("room", "sender", "body", "created_at", "company")
    list_filter = ("company",)
    search_fields = ("body",)


admin.site.register(MessageRead)
