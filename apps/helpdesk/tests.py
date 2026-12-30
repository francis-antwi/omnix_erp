"""Helpdesk tests: SLA deadlines, replies, status workflow."""

from django.test import TestCase
from django.utils import timezone

from apps.company.models import Company
from apps.core.exceptions import BusinessRuleError
from apps.helpdesk import services
from apps.helpdesk.models import SlaPolicy, TicketCategory


class HelpdeskTests(TestCase):
    """Helpdesk service behaviour."""

    def setUp(self):
        self.company = Company.objects.create(name="Helpdesk Co")
        self.category = TicketCategory.all_objects.create(company=self.company, name="Technical")
        self.sla = SlaPolicy.all_objects.create(company=self.company, name="Urgent SLA", priority="urgent", response_hours=1, resolution_hours=4)

    def test_create_ticket_sets_sla_due_date(self):
        before = timezone.now()
        ticket = services.create_ticket(self.company, "Server down", "The server is unreachable", priority="urgent", category=self.category, requester_name="Customer")
        self.assertEqual(ticket.sla, self.sla)
        self.assertIsNotNone(ticket.due_at)
        delta = ticket.due_at - before
        self.assertGreaterEqual(delta.total_seconds(), 4 * 3600 - 5)
        self.assertTrue(ticket.number.startswith("TKT-"))

    def test_reply_moves_open_to_in_progress_and_internal_note_does_not(self):
        ticket = services.create_ticket(self.company, "Question", "How do I export?")
        services.add_reply(ticket, None, "Internal note", is_internal=True)
        ticket.refresh_from_db()
        self.assertEqual(ticket.status, "open")
        services.add_reply(ticket, None, "We are looking into it")
        ticket.refresh_from_db()
        self.assertEqual(ticket.status, "in_progress")
        self.assertEqual(ticket.replies.count(), 2)

    def test_resolve_and_reopen(self):
        ticket = services.create_ticket(self.company, "Printer", "Paper jam")
        services.resolve_ticket(ticket)
        ticket.refresh_from_db()
        self.assertEqual(ticket.status, "resolved")
        self.assertIsNotNone(ticket.resolved_at)
        with self.assertRaises(BusinessRuleError):
            services.resolve_ticket(ticket)
        services.reopen_ticket(ticket)
        ticket.refresh_from_db()
        self.assertEqual(ticket.status, "open")
        self.assertIsNone(ticket.resolved_at)

    def test_blank_reply_rejected(self):
        ticket = services.create_ticket(self.company, "Empty", "Test")
        with self.assertRaises(BusinessRuleError):
            services.add_reply(ticket, None, "   ")
