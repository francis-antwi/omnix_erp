"""Calendar tests: aggregated feed and month grid."""

from datetime import date, datetime

from django.test import TestCase
from django.utils import timezone

from apps.calendar import services
from apps.calendar.models import Event
from apps.company.models import Company
from apps.hr.models import Employee, Holiday, LeaveRequest, LeaveType


class CalendarTests(TestCase):
    """Calendar service behaviour."""

    def setUp(self):
        self.company = Company.objects.create(name="Calendar Co")
        tz = timezone.get_current_timezone()
        self.event = Event.all_objects.create(company=self.company, title="Board meeting", event_type="meeting", start=timezone.make_aware(datetime(2026, 3, 10, 10, 0), tz), end=timezone.make_aware(datetime(2026, 3, 10, 11, 30), tz), location="Room A")
        employee = Employee.all_objects.create(company=self.company, first_name="Leave", last_name="Taker", basic_salary=1000)
        leave_type = LeaveType.all_objects.create(company=self.company, name="Annual")
        LeaveRequest.all_objects.create(company=self.company, employee=employee, leave_type=leave_type, start_date=date(2026, 3, 12), end_date=date(2026, 3, 13), status="approved")
        Holiday.all_objects.create(company=self.company, name="Founders Day", date=date(2026, 3, 15))

    def test_feed_combines_sources(self):
        items = services.calendar_feed(self.company, date(2026, 3, 1), date(2026, 3, 31))
        types = {item["type"] for item in items}
        self.assertEqual(types, {"meeting", "leave", "holiday"})
        self.assertEqual(items[0]["title"], "Board meeting")

    def test_feed_excludes_other_company(self):
        other = Company.objects.create(name="Other Co")
        Event.all_objects.create(company=other, title="Other event", start=timezone.now())
        items = services.calendar_feed(other, date(2026, 1, 1), date(2027, 1, 1))
        self.assertEqual([i["title"] for i in items], ["Other event"])

    def test_month_grid(self):
        weeks = services.month_grid(2026, 3)
        self.assertTrue(all(len(week) == 7 for week in weeks))
        self.assertEqual(weeks[0][0].weekday(), 0)

    def test_items_by_day(self):
        items = services.calendar_feed(self.company, date(2026, 3, 1), date(2026, 3, 31))
        grouped = services.items_by_day(items)
        self.assertIn("2026-03-10", grouped)
        self.assertEqual(grouped["2026-03-10"][0]["title"], "Board meeting")
