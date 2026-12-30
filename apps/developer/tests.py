"""Tests for the developer dashboard: user management, companies, billing and plans."""

from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import Role, User
from apps.billing.models import Plan, Subscription, SubscriptionInvoice, add_months
from apps.company.models import Company
from apps.company.services import provision_company


class DeveloperDashboardTests(TestCase):
    """Superuser-only platform management pages."""

    def setUp(self):
        Role.ensure_defaults()
        Plan.ensure_defaults()
        self.company = Company.objects.create(name="Alpha Co")
        provision_company(self.company)
        self.other_company = Company.objects.create(name="Beta Co")
        provision_company(self.other_company)
        self.admin = User.objects.create_user(
            email="alpha-admin@dev.test", password="Str0ngPass!234", first_name="Alpha",
            company=self.company, role=Role.get_default("administrator"),
        )
        self.dev = User.objects.create_superuser(email="dev@platform.test", password="Str0ngPass!234", first_name="Dev", company=self.company)
        self.client.force_login(self.dev)

    def test_only_superuser_can_open_dashboard(self):
        response = self.client.get(reverse("developer:home"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Developer dashboard")
        self.assertContains(response, "Manage users")
        self.client.logout()
        self.assertEqual(self.client.get(reverse("developer:home")).status_code, 302)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse("developer:home")).status_code, 403)
        self.assertEqual(self.client.get(reverse("developer:users")).status_code, 403)

    def test_users_list_search_filter_and_toggle(self):
        other = User.objects.create_user(
            email="beta-user@dev.test", password="Str0ngPass!234", first_name="Beta",
            company=self.other_company, role=Role.get_default("employee"),
        )
        response = self.client.get(reverse("developer:users"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "alpha-admin@dev.test")
        self.assertContains(response, "beta-user@dev.test")
        filtered = self.client.get(reverse("developer:users"), {"company": self.other_company.pk})
        self.assertContains(filtered, "beta-user@dev.test")
        self.assertNotContains(filtered, "alpha-admin@dev.test")
        found = self.client.get(reverse("developer:users"), {"q": "Beta"})
        self.assertContains(found, "beta-user@dev.test")
        self.assertNotContains(found, "alpha-admin@dev.test")
        toggled = self.client.post(reverse("developer:user_toggle", args=[other.pk]))
        self.assertEqual(toggled.status_code, 302)
        other.refresh_from_db()
        self.assertFalse(other.is_active)
        self.client.post(reverse("developer:user_toggle", args=[other.pk]))
        other.refresh_from_db()
        self.assertTrue(other.is_active)
        self.client.post(reverse("developer:user_toggle", args=[self.dev.pk]))
        self.dev.refresh_from_db()
        self.assertTrue(self.dev.is_active)

    def test_create_and_edit_user(self):
        response = self.client.get(reverse("developer:user_create"))
        self.assertEqual(response.status_code, 200)
        payload = {
            "email": "new-user@dev.test",
            "first_name": "New",
            "last_name": "User",
            "phone": "+233 20 000 0000",
            "company": self.other_company.pk,
            "role": Role.get_default("employee").pk,
            "password": "Str0ngPass!234",
            "is_active": "on",
        }
        created = self.client.post(reverse("developer:user_create"), payload)
        self.assertEqual(created.status_code, 302)
        user = User.objects.get(email="new-user@dev.test")
        self.assertEqual(user.company, self.other_company)
        self.assertTrue(user.is_active)
        self.assertTrue(user.email_verified)
        self.assertTrue(user.check_password("Str0ngPass!234"))

        bad = self.client.post(reverse("developer:user_create"), {**payload, "email": "nopass@dev.test", "password": ""})
        self.assertEqual(bad.status_code, 200)
        self.assertContains(bad, "This field is required.")
        dup = self.client.post(reverse("developer:user_create"), {**payload, "email": "alpha-admin@dev.test"})
        self.assertEqual(dup.status_code, 200)
        self.assertContains(dup, "already in use")

        edited = self.client.post(reverse("developer:user_edit", args=[user.pk]), {**payload, "email": "new-user@dev.test", "first_name": "Renamed", "role": Role.get_default("administrator").pk, "password": ""})
        self.assertEqual(edited.status_code, 302)
        user.refresh_from_db()
        self.assertEqual(user.first_name, "Renamed")
        self.assertEqual(user.role.slug, "administrator")
        self.assertTrue(user.check_password("Str0ngPass!234"))
        self.assertEqual(self.client.get(reverse("developer:user_edit", args=[user.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("developer:user_edit", args=[self.dev.pk])).status_code, 200)

    def test_companies_and_subscription_management(self):
        response = self.client.get(reverse("developer:companies"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Alpha Co")
        self.assertContains(response, "Beta Co")
        detail = self.client.get(reverse("developer:company_detail", args=[self.company.pk]))
        self.assertEqual(detail.status_code, 200)
        self.assertContains(detail, "This company has no subscription yet")
        starter = Plan.objects.get(slug="starter")
        business = Plan.objects.get(slug="business")
        started = self.client.post(reverse("developer:company_detail", args=[self.company.pk]), {"action": "start", "plan": starter.pk, "cycle": "quarterly"})
        self.assertEqual(started.status_code, 302)
        subscription = Subscription.objects.get(company=self.company)
        self.assertEqual(subscription.status, "pending")
        self.assertEqual(subscription.cycle, "quarterly")
        self.assertEqual(subscription.amount, starter.quarterly_price)
        invoice = subscription.invoices.get()
        self.assertEqual(invoice.status, "unpaid")
        today = timezone.localdate()
        paid = self.client.post(
            reverse("developer:company_detail", args=[self.company.pk]),
            {"action": "pay_invoice", "invoice_id": invoice.pk, "payment_method": "Bank", "reference": "TX-9"},
        )
        self.assertEqual(paid.status_code, 302)
        invoice.refresh_from_db()
        subscription.refresh_from_db()
        self.assertEqual(invoice.status, "paid")
        self.assertEqual(invoice.reference, "TX-9")
        self.assertEqual(subscription.status, "active")
        self.assertEqual(subscription.current_period_end, add_months(today, 3))
        renewed = self.client.post(reverse("developer:company_detail", args=[self.company.pk]), {"action": "renew"})
        self.assertEqual(renewed.status_code, 302)
        self.assertEqual(subscription.invoices.filter(status="unpaid").count(), 1)
        changed = self.client.post(reverse("developer:company_detail", args=[self.company.pk]), {"action": "change_plan", "plan": business.pk, "cycle": "annual"})
        self.assertEqual(changed.status_code, 302)
        subscription.refresh_from_db()
        self.assertEqual(subscription.plan, business)
        self.assertEqual(subscription.cycle, "annual")
        self.assertEqual(subscription.amount, business.annual_price)
        self.client.post(reverse("developer:company_detail", args=[self.company.pk]), {"action": "cancel"})
        subscription.refresh_from_db()
        self.assertEqual(subscription.status, "cancelled")
        self.client.post(reverse("developer:company_detail", args=[self.company.pk]), {"action": "reactivate"})
        subscription.refresh_from_db()
        self.assertEqual(subscription.status, "active")
        toggled = self.client.post(reverse("developer:company_toggle", args=[self.company.pk]))
        self.assertEqual(toggled.status_code, 302)
        self.company.refresh_from_db()
        self.assertFalse(self.company.is_active)
        self.assertEqual(self.client.get(reverse("developer:company_detail", args=[self.other_company.pk])).status_code, 200)

    def test_billing_overview(self):
        from apps.billing import services as billing

        subscription = billing.create_subscription(self.company, plan=Plan.default(), cycle="monthly", trial_days=0)
        invoice = subscription.invoices.get()
        response = self.client.get(reverse("developer:billing"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, invoice.number)
        self.assertContains(response, "Alpha Co")
        self.assertContains(response, "unpaid invoice")

    def test_plans_list_create_and_edit(self):
        response = self.client.get(reverse("developer:plans"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Starter")
        payload = {
            "name": "Custom", "slug": "", "description": "Custom plan", "monthly_price": "15.00",
            "quarterly_price": "40.00", "annual_price": "150.00", "currency": "usd", "sort_order": "9",
            "is_active": "on",
        }
        created = self.client.post(reverse("developer:plan_create"), payload)
        self.assertEqual(created.status_code, 302)
        plan = Plan.objects.get(slug="custom")
        self.assertEqual(plan.currency, "USD")
        edited = self.client.post(reverse("developer:plan_edit", args=[plan.pk]), {**payload, "name": "Custom Plus", "monthly_price": "19.00", "is_default": "on"})
        self.assertEqual(edited.status_code, 302)
        plan.refresh_from_db()
        self.assertEqual(plan.name, "Custom Plus")
        self.assertEqual(plan.monthly_price, Decimal("19.00"))
        self.assertTrue(plan.is_default)
        self.assertEqual(self.client.get(reverse("developer:plan_edit", args=[plan.pk])).status_code, 200)
        self.assertEqual(SubscriptionInvoice.objects.count(), 0)
