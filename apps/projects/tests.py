"""Project tests: summary, Kanban and Gantt data."""

from datetime import date
from decimal import Decimal

from django.test import TestCase

from apps.company.models import Company
from apps.projects import services
from apps.projects.models import Milestone, Project, ProjectExpense, ProjectTask, TimeEntry


class ProjectTests(TestCase):
    """Project service behaviour."""

    def setUp(self):
        self.company = Company.objects.create(name="Projects Co")
        self.project = Project.all_objects.create(company=self.company, name="ERP Rollout", budget=Decimal("10000"), start_date=date(2026, 1, 1), end_date=date(2026, 6, 30), progress=40)
        self.milestone = Milestone.all_objects.create(company=self.company, project=self.project, name="Go live", due_date=date(2026, 6, 30))
        self.task_one = ProjectTask.all_objects.create(company=self.company, project=self.project, milestone=self.milestone, title="Design", status="done", start_date=date(2026, 1, 1), due_date=date(2026, 1, 20), progress=100)
        self.task_two = ProjectTask.all_objects.create(company=self.company, project=self.project, title="Build", status="in_progress", start_date=date(2026, 1, 21), due_date=date(2026, 3, 31), progress=50)
        TimeEntry.all_objects.create(company=self.company, project=self.project, task=self.task_one, hours=Decimal("8.00"), date=date(2026, 1, 5))
        TimeEntry.all_objects.create(company=self.company, project=self.project, task=self.task_two, hours=Decimal("12.50"), date=date(2026, 1, 22))
        ProjectExpense.all_objects.create(company=self.company, project=self.project, title="Licences", amount=Decimal("1500.00"))

    def test_project_code_generated(self):
        self.assertEqual(self.project.code, "PRJ-0001")

    def test_summary(self):
        summary = services.project_summary(self.project)
        self.assertEqual(summary["tasks_total"], 2)
        self.assertEqual(summary["task_counts"]["done"], 1)
        self.assertEqual(summary["task_counts"]["in_progress"], 1)
        self.assertEqual(summary["hours_logged"], Decimal("20.50"))
        self.assertEqual(summary["expenses_total"], Decimal("1500.00"))
        self.assertEqual(summary["budget_remaining"], Decimal("8500.00"))

    def test_kanban_board(self):
        board = services.kanban_board(self.project)
        columns = {column["status"]: column for column in board}
        self.assertEqual(len(columns["in_progress"]["tasks"]), 1)
        self.assertEqual(len(columns["todo"]["tasks"]), 0)

    def test_gantt_data(self):
        rows = services.gantt_data(self.project)
        self.assertEqual(rows[0]["title"], "Design")
        self.assertEqual(rows[0]["start"], "2026-01-01")
        self.assertEqual(rows[1]["end"], "2026-03-31")
