"""Dashboard tests: login required, renders for company users."""

from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import User
from apps.company.models import Company


class DashboardTests(TestCase):
    """Dashboard access and rendering."""

    def test_requires_login(self):
        response = self.client.get(reverse("dashboard:home"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("/accounts/login/", response["Location"])

    def test_renders_for_company_user(self):
        company = Company.objects.create(name="Dash Co")
        user = User.objects.create_user(email="dash@dash.test", password="Str0ngPass!234", first_name="Dash", company=company)
        self.client.force_login(user)
        response = self.client.get(reverse("dashboard:home"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Dashboard")
        self.assertContains(response, "Dash Co")
