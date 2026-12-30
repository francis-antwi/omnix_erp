"""Tests for billing: plans, sign-up subscription, invoices and access gate."""

from datetime import date
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import Role, User
from apps.accounts.services import register_user
from apps.company.models import Company
from apps.company.services import provision_company

from . import services
from .models import Plan, Subscription, add_months


class PlanAndPeriodTests(TestCase):
    """Plan defaults, prices and month arithmetic."""

    def test_default_plans_and_prices(self):
        plans = Plan.ensure_defaults()
        self.assertEqual(len(plans), 3)
        starter = Plan.objects.get(slug="starter")
        self.assertTrue(starter.is_default)
        self.assertEqual(starter.price_for("monthly"), Decimal("29.00"))
        self.assertEqual(starter.price_for("quarterly"), Decimal("79.00"))
        self.assertEqual(starter.price_for("annual"), Decimal("290.00"))
        self.assertEqual(Plan.default(), starter)
        self.assertEqual(len(Plan.ensure_defaults()), 3)

    def test_add_months_handles_month_ends(self):
        self.assertEqual(add_months(date(2026, 1, 31), 1), date(2026, 2, 28))
        self.assertEqual(add_months(date(2026, 1, 31), 3), date(2026, 4, 30))
        self.assertEqual(add_months(date(2026, 12, 15), 12), date(2027, 12, 15))
        self.assertEqual(add_months(date(2024, 1, 31), 1), date(2024, 2, 29))


class SubscriptionServiceTests(TestCase):
    """Sign-up subscription, payment, renewal and cancellation."""

    def setUp(self):
        Role.ensure_defaults()
        Plan.ensure_defaults()
        self.starter = Plan.objects.get(slug="starter")
        self.business = Plan.objects.get(slug="business")

    def _company(self, name):
        company = Company.objects.create(name=name)
        provision_company(company)
        return company

    def test_register_creates_trial_subscription_and_invoice(self):
        user = register_user(
            email="trial@billing.test", password="Str0ngPass!234", first_name="Tri",
            company_name="Trial Co", verified=True, plan=self.business, cycle="quarterly",
        )
        subscription = Subscription.objects.get(company=user.company)
        self.assertEqual(subscription.status, "trialing")
        self.assertEqual(subscription.plan, self.business)
        self.assertEqual(subscription.cycle, "quarterly")
        self.assertEqual(subscription.amount, self.business.quarterly_price)
        self.assertTrue(subscription.is_usable)
        invoice = subscription.invoices.get()
        self.assertEqual(invoice.status, "unpaid")
        self.assertEqual(invoice.amount, self.business.quarterly_price)
        self.assertEqual(invoice.period_start, subscription.current_period_end)
        self.assertEqual(invoice.period_end, add_months(invoice.period_start, 3))
        self.assertTrue(invoice.number.startswith("SUB-"))

    def test_register_without_plan_uses_default_plan(self):
        user = register_user(email="default@billing.test", password="Str0ngPass!234", company_name="Def Co", verified=True)
        subscription = Subscription.objects.get(company=user.company)
        self.assertEqual(subscription.plan, self.starter)
        self.assertEqual(subscription.cycle, "monthly")

    def test_mark_invoice_paid_activates_and_renewal_extends(self):
        company = self._company("Paid Co")
        subscription = services.create_subscription(company, plan=self.starter, cycle="monthly", trial_days=0)
        self.assertEqual(subscription.status, "pending")
        self.assertFalse(subscription.is_usable)
        today = timezone.localdate()
        invoice = subscription.invoices.get()
        services.mark_invoice_paid(invoice, method="Bank", reference="TX-1")
        subscription.refresh_from_db()
        invoice.refresh_from_db()
        self.assertEqual(subscription.status, "active")
        self.assertTrue(subscription.is_usable)
        self.assertEqual(subscription.current_period_start, today)
        self.assertEqual(subscription.current_period_end, add_months(today, 1))
        self.assertEqual(invoice.status, "paid")
        self.assertEqual(invoice.payment_method, "Bank")
        self.assertEqual(invoice.reference, "TX-1")
        self.assertIsNotNone(invoice.paid_at)
        self.assertEqual(invoice.period_end, subscription.current_period_end)

        renewal = services.renew_subscription(subscription)
        self.assertEqual(renewal.status, "unpaid")
        self.assertEqual(renewal.period_start, subscription.current_period_end)
        self.assertEqual(renewal.period_end, add_months(subscription.current_period_end, 1))
        self.assertEqual(services.renew_subscription(subscription).pk, renewal.pk)
        services.mark_invoice_paid(renewal)
        subscription.refresh_from_db()
        self.assertEqual(subscription.current_period_start, invoice.period_end)
        self.assertEqual(subscription.current_period_end, add_months(invoice.period_end, 1))

    def test_change_cancel_and_reactivate(self):
        company = self._company("Change Co")
        subscription = services.create_subscription(company, plan=self.starter, cycle="monthly", trial_days=0)
        services.mark_invoice_paid(subscription.invoices.get())
        subscription.refresh_from_db()
        services.change_subscription(subscription, self.business, "annual")
        subscription.refresh_from_db()
        self.assertEqual(subscription.plan, self.business)
        self.assertEqual(subscription.cycle, "annual")
        self.assertEqual(subscription.amount, self.business.annual_price)
        services.cancel_subscription(subscription)
        subscription.refresh_from_db()
        self.assertEqual(subscription.status, "cancelled")
        self.assertFalse(subscription.auto_renew)
        self.assertTrue(subscription.is_usable)
        services.reactivate_subscription(subscription)
        subscription.refresh_from_db()
        self.assertEqual(subscription.status, "active")
        self.assertTrue(subscription.auto_renew)


class BillingAccessTests(TestCase):
    """Company billing page and the middleware gate."""

    def setUp(self):
        Role.ensure_defaults()
        Plan.ensure_defaults()
        self.company = Company.objects.create(name="Access Co")
        provision_company(self.company)
        self.user = User.objects.create_user(
            email="access@billing.test", password="Str0ngPass!234", first_name="Access",
            company=self.company, role=Role.get_default("administrator"),
        )

    def test_billing_page_shows_plan_and_invoices(self):
        subscription = services.create_subscription(self.company, plan=Plan.default(), cycle="monthly", trial_days=0)
        invoice = services.mark_invoice_paid(subscription.invoices.get())
        self.client.force_login(self.user)
        response = self.client.get(reverse("billing:overview"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, subscription.plan.name)
        self.assertContains(response, invoice.number)
        self.assertContains(response, "Active")

    def test_pending_subscription_blocks_modules(self):
        services.create_subscription(self.company, plan=Plan.default(), cycle="monthly", trial_days=0)
        self.client.force_login(self.user)
        response = self.client.get(reverse("dashboard:home"))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("billing:overview"))
        self.assertEqual(self.client.get(reverse("billing:overview")).status_code, 200)

    def test_active_and_legacy_companies_are_allowed(self):
        subscription = services.create_subscription(self.company, plan=Plan.default(), cycle="monthly", trial_days=0)
        services.mark_invoice_paid(subscription.invoices.get())
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse("dashboard:home")).status_code, 200)
        legacy = Company.objects.create(name="Legacy Co")
        provision_company(legacy)
        legacy_user = User.objects.create_user(
            email="legacy@billing.test", password="Str0ngPass!234", first_name="Legacy",
            company=legacy, role=Role.get_default("administrator"),
        )
        self.client.force_login(legacy_user)
        self.assertEqual(self.client.get(reverse("dashboard:home")).status_code, 200)

    def test_superuser_bypasses_billing_gate(self):
        services.create_subscription(self.company, plan=Plan.default(), cycle="monthly", trial_days=0)
        dev = User.objects.create_superuser(email="dev@billing.test", password="Str0ngPass!234", first_name="Dev", company=self.company)
        self.client.force_login(dev)
        self.assertEqual(self.client.get(reverse("dashboard:home")).status_code, 200)


class PlanLimitTests(TestCase):
    """Plan limits: max active users and allowed modules per plan."""

    def setUp(self):
        Role.ensure_defaults()
        Plan.ensure_defaults()
        self.starter = Plan.objects.get(slug="starter")
        self.enterprise = Plan.objects.get(slug="enterprise")
        self.company = Company.objects.create(name="Limit Co")
        provision_company(self.company)
        self.subscription = services.create_subscription(self.company, plan=self.starter, cycle="monthly", trial_days=14)
        self.admin = User.objects.create_user(
            email="limit-admin@billing.test", password="Str0ngPass!234", first_name="Limit",
            company=self.company, role=Role.get_default("administrator"),
        )
        self.client.force_login(self.admin)

    def test_default_plan_limits(self):
        self.assertEqual(self.starter.max_users, 5)
        self.assertTrue(self.starter.allows_app("sales"))
        self.assertTrue(self.starter.allows_app("accounts"))
        self.assertFalse(self.starter.allows_app("accounting"))
        self.assertEqual(self.enterprise.max_users, 0)
        self.assertEqual(self.enterprise.allowed_modules, [])
        self.assertTrue(self.enterprise.allows_app("integrations"))
        self.assertIsNone(self.enterprise.allowed_apps)

    def test_plan_module_blocks_web_and_api(self):
        blocked = self.client.get("/accounting/accounts/")
        self.assertEqual(blocked.status_code, 403)
        allowed = self.client.get("/sales/invoices/")
        self.assertEqual(allowed.status_code, 200)
        api_blocked = self.client.get("/api/v1/accounting/accounts/")
        self.assertEqual(api_blocked.status_code, 403)
        self.assertIn("not included in your company plan", api_blocked.content.decode())

    def test_navigation_hides_modules_outside_plan(self):
        from apps.core.navigation import build_navigation

        sections = build_navigation(self.admin, self.company)
        labels = [item["label"] for section in sections for item in section["items"]]
        self.assertIn("Sales", labels)
        self.assertNotIn("Sales Invoice", labels)
        self.assertNotIn("Accounting", labels)
        self.assertNotIn("Analytics", labels)

        self.subscription.plan = self.enterprise
        self.subscription.save()
        sections = build_navigation(self.admin, self.company)
        labels = [item["label"] for section in sections for item in section["items"]]
        self.assertIn("Accounting", labels)
        self.assertIn("Analytics", labels)

    def test_module_hub_lists_screens_and_checks_plan(self):
        response = self.client.get(reverse("module_hub", args=["sales"]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Sales Invoice")
        self.assertContains(response, "Quotation")
        blocked = self.client.get(reverse("module_hub", args=["accounting"]))
        self.assertEqual(blocked.status_code, 403)
        missing = self.client.get(reverse("module_hub", args=["not-an-app"]))
        self.assertEqual(missing.status_code, 404)

    def test_seat_limit_on_team_member_create(self):
        self.starter.max_users = 1
        self.starter.save(update_fields=["max_users"])
        response = self.client.post(
            reverse("accounts_users_create"),
            {
                "email": "extra@billing.test",
                "first_name": "Extra",
                "last_name": "User",
                "phone": "",
                "role": Role.get_default("employee").pk,
                "branch": "",
                "is_active": "on",
                "password": "Str0ngPass!234",
            },
        )
        self.assertIn(response.status_code, (200, 302))
        self.assertFalse(User.objects.filter(email="extra@billing.test").exists())
        self.assertEqual(services.active_seat_count(self.company), 1)

    def test_seat_limit_service_frees_when_user_deactivates(self):
        from apps.core.exceptions import BusinessRuleError

        self.starter.max_users = 1
        self.starter.save(update_fields=["max_users"])
        with self.assertRaises(BusinessRuleError):
            services.ensure_seat_available(self.company)
        self.admin.is_active = False
        self.admin.save(update_fields=["is_active"])
        services.ensure_seat_available(self.company)

    def test_api_user_create_respects_seat_limit(self):
        self.starter.max_users = 1
        self.starter.save(update_fields=["max_users"])
        response = self.client.post(
            "/api/v1/accounts/users/",
            {
                "email": "api-extra@billing.test",
                "first_name": "Api",
                "password": "Str0ngPass!234",
                "role": Role.get_default("employee").pk,
                "is_active": True,
            },
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(User.objects.filter(email="api-extra@billing.test").exists())


class AutoRenewalTests(TestCase):
    """Auto renewal: due active subscriptions renew, create an invoice, extend access and email."""

    def setUp(self):
        from datetime import timedelta

        Role.ensure_defaults()
        Plan.ensure_defaults()
        self.starter = Plan.objects.get(slug="starter")
        self.company = Company.objects.create(name="Renew Co", email="billing@renew.test")
        provision_company(self.company)
        self.user = User.objects.create_user(
            email="renew-admin@billing.test", password="Str0ngPass!234", first_name="Renew",
            company=self.company, role=Role.get_default("administrator"),
        )
        self.subscription = services.create_subscription(self.company, plan=self.starter, cycle="monthly", trial_days=0)
        services.mark_invoice_paid(self.subscription.invoices.get())
        self.subscription.refresh_from_db()
        self.today = timezone.localdate()
        self.old_end = self.today - timedelta(days=1)

    def _expire_subscription(self, auto_renew=True, status="active"):
        self.subscription.current_period_start = add_months(self.old_end, -1)
        self.subscription.current_period_end = self.old_end
        self.subscription.auto_renew = auto_renew
        self.subscription.status = status
        self.subscription.save()

    def test_due_active_subscription_renews_and_emails(self):
        from django.core import mail

        self._expire_subscription()
        renewed = services.run_auto_renewals_for_company(self.company)
        self.assertEqual(len(renewed), 1)
        invoice = renewed[0]
        self.assertEqual(invoice.status, "unpaid")
        self.assertEqual(invoice.period_start, self.old_end)
        self.assertEqual(invoice.period_end, add_months(self.old_end, 1))
        self.assertEqual(invoice.amount, self.starter.monthly_price)
        self.subscription.refresh_from_db()
        self.assertEqual(self.subscription.status, "active")
        self.assertTrue(self.subscription.is_usable)
        self.assertEqual(self.subscription.current_period_start, self.old_end)
        self.assertEqual(self.subscription.current_period_end, add_months(self.old_end, 1))
        self.assertTrue(any("billing@renew.test" in message.to and invoice.number in message.body for message in mail.outbox))
        self.assertEqual(services.run_auto_renewals_for_company(self.company), [])
        self.assertEqual(self.subscription.invoices.filter(status="unpaid").count(), 1)

    def test_manual_payment_after_renewal_does_not_extend_twice(self):
        self._expire_subscription()
        invoice = services.run_auto_renewals_for_company(self.company)[0]
        self.subscription.refresh_from_db()
        end = self.subscription.current_period_end
        self.assertEqual(end, add_months(self.old_end, 1))
        services.mark_invoice_paid(invoice)
        invoice.refresh_from_db()
        self.subscription.refresh_from_db()
        self.assertEqual(invoice.status, "paid")
        self.assertEqual(self.subscription.current_period_end, end)

    def test_auto_renew_off_expires_and_blocks_access(self):
        self._expire_subscription(auto_renew=False)
        self.assertEqual(services.run_auto_renewals_for_company(self.company, notify=False), [])
        self.client.force_login(self.user)
        response = self.client.get(reverse("dashboard:home"))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("billing:overview"))

    def test_trial_does_not_auto_renew(self):
        self._expire_subscription(status="trialing")
        self.assertEqual(services.run_auto_renewals_for_company(self.company, notify=False), [])
        self.subscription.refresh_from_db()
        self.assertEqual(self.subscription.status, "trialing")

    def test_company_request_triggers_auto_renewal(self):
        self._expire_subscription()
        self.client.force_login(self.user)
        response = self.client.get(reverse("dashboard:home"))
        self.assertEqual(response.status_code, 200)
        self.subscription.refresh_from_db()
        self.assertEqual(self.subscription.current_period_end, add_months(self.old_end, 1))
        self.assertEqual(self.subscription.invoices.filter(status="unpaid").count(), 1)

    def test_management_command_renews_due_subscriptions(self):
        from django.core.management import call_command

        self._expire_subscription()
        out = []
        call_command("run_auto_renewals", "--no-email", stdout=type("Out", (), {"write": lambda self, text: out.append(text)})())
        self.assertIn("Auto renewed 1", "".join(out))
        self.subscription.refresh_from_db()
        self.assertEqual(self.subscription.current_period_end, add_months(self.old_end, 1))

    def test_developer_toggle_auto_renew(self):
        dev = User.objects.create_superuser(email="renew-dev@billing.test", password="Str0ngPass!234", first_name="Dev")
        self.client.force_login(dev)
        url = reverse("developer:company_detail", args=[self.company.pk])
        self.client.post(url, {"action": "toggle_auto_renew"})
        self.subscription.refresh_from_db()
        self.assertFalse(self.subscription.auto_renew)
        self.client.post(url, {"action": "toggle_auto_renew"})
        self.subscription.refresh_from_db()
        self.assertTrue(self.subscription.auto_renew)
