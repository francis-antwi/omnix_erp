"""Admin configuration for helpdesk."""

from django.contrib import admin

from .models import SlaPolicy, Ticket, TicketCategory, TicketReply


class TicketReplyInline(admin.TabularInline):
    model = TicketReply
    extra = 0


@admin.register(Ticket)
class TicketAdmin(admin.ModelAdmin):
    list_display = ("number", "subject", "priority", "status", "assigned_to", "due_at", "company")
    list_filter = ("status", "priority", "company")
    search_fields = ("number", "subject", "requester_email")
    inlines = [TicketReplyInline]


admin.site.register(TicketCategory)
admin.site.register(SlaPolicy)
