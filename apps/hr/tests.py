"""HR tests: employee numbering, leave workflow and summaries."""

from datetime import date, timedelta

from django.test import TestCase

from apps.accounts.models import User
from apps.company.models import Company
from apps.core.exceptions import BusinessRuleError
from apps.hr import services
from apps.hr.models import Attendance, Department, Employee, LeaveRequest, LeaveType


class HRTests(TestCase):
    """HR service behaviour."""

    def setUp(self):
        self.company = Company.objects.create(name="HR Co")
        self.user = User.objects.create_user(email="hr@hr.test", password="Str0ngPass!234", first_name="Hr", company=self.company)
        self.dept = Department.all_objects.create(company=self.company, name="Engineering")
        self.employee = Employee.all_objects.create(company=self.company, first_name="Ada", last_name="Lovelace", department=self.dept, basic_salary=5000)

    def test_employee_number_auto(self):
        self.assertEqual(self.employee.employee_number, "EMP-0001")
        second = Employee.all_objects.create(company=self.company, first_name="Alan", last_name="Turing")
        self.assertEqual(second.employee_number, "EMP-0002")

    def test_leave_days_inclusive(self):
        leave_type = LeaveType.all_objects.create(company=self.company, name="Annual")
        leave = LeaveRequest.all_objects.create(company=self.company, employee=self.employee, leave_type=leave_type, start_date=date(2026, 3, 1), end_date=date(2026, 3, 3))
        self.assertEqual(leave.days, 3)

    def test_leave_approval_workflow(self):
        leave_type = LeaveType.all_objects.create(company=self.company, name="Sick")
        leave = LeaveRequest.all_objects.create(company=self.company, employee=self.employee, leave_type=leave_type, start_date=date(2026, 4, 1), end_date=date(2026, 4, 2))
        services.approve_leave(leave, self.user)
        self.assertEqual(leave.status, "approved")
        self.assertEqual(leave.approved_by, self.user)
        with self.assertRaises(BusinessRuleError):
            services.approve_leave(leave, self.user)

    def test_reject_leave(self):
        leave_type = LeaveType.all_objects.create(company=self.company, name="Casual")
        leave = LeaveRequest.all_objects.create(company=self.company, employee=self.employee, leave_type=leave_type, start_date=date(2026, 5, 1), end_date=date(2026, 5, 1))
        services.reject_leave(leave, self.user)
        self.assertEqual(leave.status, "rejected")

    def test_attendance_summary(self):
        today = date.today()
        Attendance.all_objects.create(company=self.company, employee=self.employee, date=today, status="present")
        Attendance.all_objects.create(company=self.company, employee=self.employee, date=today - timedelta(days=1), status="absent")
        summary = services.employee_attendance_summary(self.employee, today - timedelta(days=7), today)
        self.assertEqual(summary["present"], 1)
        self.assertEqual(summary["absent"], 1)
