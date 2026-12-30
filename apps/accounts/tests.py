"""Accounts tests: registration, login policy, CAPTCHA, 2FA, devices, sessions and the auth API."""

import re

import pyotp
from django.contrib.auth.tokens import default_token_generator
from django.core import mail
from django.core.cache import cache
from unittest.mock import patch

from django.test import Client, RequestFactory, TestCase, override_settings
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from rest_framework.test import APIClient

from apps.accounts import services
from apps.accounts.models import LoginAttempt, Role, User, UserDevice
from apps.company.models import Branch, Company
from apps.company.services import provision_company

PASSWORD = "Str0ngPass!234"
NEW_PASSWORD = "N3wStr0ngPass!456"


class AccountTestMixin:
    """Shared fixtures: one company with an Administrator and an Employee."""

    def setUp(self):
        Role.ensure_defaults()
        self.company = Company.objects.create(name="Auth Co")
        provision_company(self.company)
        self.admin = User.objects.create_user(
            email="admin@auth.test", password=PASSWORD, first_name="Ada", last_name="Admin",
            company=self.company, role=Role.get_default("administrator"),
        )
        self.employee = User.objects.create_user(
            email="employee@auth.test", password=PASSWORD, first_name="Eve", last_name="Employee",
            company=self.company, role=Role.get_default("employee"),
        )
        self.admin_role = Role.get_default("administrator")


class AccountServiceTests(AccountTestMixin, TestCase):
    """Service-level behaviour for registration, tokens, CAPTCHA and 2FA."""

    def setUp(self):
        super().setUp()
        cache.clear()

    def test_register_user_creates_company_and_administrator(self):
        user = services.register_user(
            email="New@Owner.test", password=PASSWORD, first_name="New", last_name="Owner",
            company_name="Owner Co", verified=True,
        )
        self.assertEqual(user.email, "new@owner.test")
        self.assertEqual(user.company.name, "Owner Co")
        self.assertEqual(user.role_slug, "administrator")
        self.assertEqual(Branch.all_objects.filter(company=user.company, is_head_office=True).count(), 1)
        with self.assertRaises(ValueError):
            services.register_user(email="new@owner.test", password=PASSWORD, first_name="Dup", verified=True)

    def test_register_user_sends_verification_email(self):
        request = RequestFactory().post("/accounts/register/")
        user = services.register_user(email="verify@owner.test", password=PASSWORD, first_name="Ver", request=request)
        self.assertFalse(user.email_verified)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("/accounts/verify-email/", mail.outbox[0].body)

    def test_email_verification_token_roundtrip(self):
        uid = urlsafe_base64_encode(force_bytes(self.employee.pk))
        token = services.make_email_token(self.employee)
        user = services.verify_email_token(uid, token)
        self.assertEqual(user.pk, self.employee.pk)
        self.employee.refresh_from_db()
        self.assertTrue(self.employee.email_verified)
        self.assertIsNone(services.verify_email_token(uid, "bad-token"))
        self.assertIsNone(services.verify_email_token("not-base64!", token))

    def test_totp_secret_verification_and_qr(self):
        secret = services.generate_totp_secret()
        code = pyotp.TOTP(secret).now()
        self.assertTrue(services.verify_totp(secret, code))
        self.assertFalse(services.verify_totp(secret, "000000"))
        self.assertFalse(services.verify_totp("", code))
        self.assertTrue(services.qr_for_totp(self.admin, secret).startswith("data:image/png;base64,"))
        self.assertIn("Omnix", services.totp_uri(self.admin, secret))

    def test_two_factor_challenge_roundtrip(self):
        challenge = services.make_two_factor_challenge(self.admin)
        self.assertEqual(services.resolve_two_factor_challenge(challenge).pk, self.admin.pk)
        self.assertIsNone(services.resolve_two_factor_challenge("wrong"))

    def test_captcha_is_single_use(self):
        captcha = services.new_captcha()
        self.assertIn("+", captcha["captcha_question"])
        answer = cache.get(f"captcha:{captcha['captcha_token']}")
        self.assertFalse(services.verify_captcha(captcha["captcha_token"], "999"))
        self.assertFalse(services.verify_captcha(captcha["captcha_token"], answer))
        fresh = services.new_captcha()
        answer = cache.get(f"captcha:{fresh['captcha_token']}")
        self.assertTrue(services.verify_captcha(fresh["captcha_token"], answer))
        self.assertFalse(services.verify_captcha(None, answer))

    def test_client_ip_prefers_forwarded_header(self):
        request = RequestFactory().get("/", HTTP_X_FORWARDED_FOR="203.0.113.9, 10.0.0.1", REMOTE_ADDR="10.0.0.2")
        self.assertEqual(services.client_ip(request), "203.0.113.9")
        request = RequestFactory().get("/", REMOTE_ADDR="10.0.0.2")
        self.assertEqual(services.client_ip(request), "10.0.0.2")

    def test_issue_tokens_includes_claims(self):
        tokens = services.issue_tokens_for_user(self.admin, remember_me=True)
        self.assertIn("access", tokens)
        self.assertIn("refresh", tokens)


class RegisterAndLoginViewTests(AccountTestMixin, TestCase):
    """Web registration, login, lockout, CAPTCHA and logout."""

    def setUp(self):
        super().setUp()
        cache.clear()

    def test_register_page_and_submit(self):
        self.assertEqual(self.client.get(reverse("accounts:register")).status_code, 200)
        response = self.client.post(reverse("accounts:register"), {
            "first_name": "Reg", "last_name": "User", "email": "reg@newco.test", "company_name": "NewCo",
            "password1": PASSWORD, "password2": PASSWORD, "terms": "on",
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("accounts:login"))
        user = User.objects.get(email="reg@newco.test")
        self.assertEqual(user.company.name, "NewCo")
        self.assertEqual(user.role.slug, "administrator")

    def test_register_rejects_mismatched_passwords(self):
        response = self.client.post(reverse("accounts:register"), {
            "first_name": "Reg", "last_name": "User", "email": "reg@newco.test", "company_name": "NewCo",
            "password1": PASSWORD, "password2": PASSWORD + "x", "terms": "on",
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "The two passwords do not match.")
        self.assertFalse(User.objects.filter(email="reg@newco.test").exists())

    def test_login_success_redirects_and_sets_session(self):
        response = self.client.post(reverse("accounts:login"), {"email": self.admin.email, "password": PASSWORD})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("dashboard:home"))
        self.assertEqual(str(self.client.session["_auth_user_id"]), str(self.admin.pk))
        self.assertTrue(UserDevice.objects.filter(user=self.admin).exists())
        self.assertEqual(LoginAttempt.objects.filter(email=self.admin.email, success=True).count(), 1)

    def test_login_honours_safe_next_parameter(self):
        response = self.client.post(reverse("accounts:login"), {"email": self.admin.email, "password": PASSWORD, "next": "/accounts/profile/"})
        self.assertEqual(response["Location"], "/accounts/profile/")
        client = Client()
        response = client.post(reverse("accounts:login"), {"email": self.admin.email, "password": PASSWORD, "next": "https://evil.test/"})
        self.assertEqual(response["Location"], reverse("dashboard:home"))

    def test_login_wrong_password_records_failure(self):
        response = self.client.post(reverse("accounts:login"), {"email": self.admin.email, "password": "wrong-password"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Invalid email or password.")
        self.assertFalse(LoginAttempt.objects.filter(email=self.admin.email, success=True).exists())
        self.assertEqual(LoginAttempt.objects.filter(email=self.admin.email, success=False).count(), 1)

    @override_settings(LOGIN_MAX_FAILURES=2)
    def test_account_locks_after_max_failures(self):
        for _ in range(2):
            self.client.post(reverse("accounts:login"), {"email": self.admin.email, "password": "wrong-password"})
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_locked)
        response = self.client.post(reverse("accounts:login"), {"email": self.admin.email, "password": PASSWORD})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "locked")

    @override_settings(CAPTCHA_AFTER_FAILURES=1, LOGIN_MAX_FAILURES=50)
    def test_captcha_required_after_failures(self):
        self.client.post(reverse("accounts:login"), {"email": self.admin.email, "password": "wrong-password"}, REMOTE_ADDR="198.51.100.7")
        blocked = self.client.post(reverse("accounts:login"), {"email": self.admin.email, "password": PASSWORD}, REMOTE_ADDR="198.51.100.7")
        self.assertEqual(blocked.status_code, 200)
        self.assertContains(blocked, "CAPTCHA")
        captcha = services.new_captcha()
        answer = cache.get(f"captcha:{captcha['captcha_token']}")
        response = self.client.post(reverse("accounts:login"), {
            "email": self.admin.email, "password": PASSWORD,
            "captcha_token": captcha["captcha_token"], "captcha_answer": answer,
        }, REMOTE_ADDR="198.51.100.7")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("dashboard:home"))

    def test_logout_view(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse("accounts:logout"))
        self.assertEqual(response.status_code, 302)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_two_factor_setup_enable_disable_and_regenerate(self):
        self.client.force_login(self.admin)
        page = self.client.get(reverse("accounts:two_factor_setup"))
        self.assertEqual(page.status_code, 200)
        self.admin.refresh_from_db()
        secret = self.admin.totp_secret
        self.assertTrue(secret)
        code = pyotp.TOTP(secret).now()
        self.client.post(reverse("accounts:two_factor_setup"), {"action": "enable", "code": code})
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.two_factor_enabled)
        self.client.post(reverse("accounts:two_factor_setup"), {"action": "disable", "password": "wrong"})
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.two_factor_enabled)
        self.client.post(reverse("accounts:two_factor_setup"), {"action": "disable", "password": PASSWORD})
        self.admin.refresh_from_db()
        self.assertFalse(self.admin.two_factor_enabled)
        self.client.post(reverse("accounts:two_factor_setup"), {"action": "regenerate"})
        self.admin.refresh_from_db()
        self.assertNotEqual(self.admin.totp_secret, secret)

    def test_two_factor_login_flow(self):
        self.admin.totp_secret = services.generate_totp_secret()
        self.admin.two_factor_enabled = True
        self.admin.save(update_fields=["totp_secret", "two_factor_enabled"])
        self.admin.refresh_from_db()
        response = self.client.post(reverse("accounts:login"), {"email": self.admin.email, "password": PASSWORD})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("accounts:two_factor_verify"))
        self.assertNotIn("_auth_user_id", self.client.session)
        bad = self.client.post(reverse("accounts:two_factor_verify"), {"code": "000000"})
        self.assertEqual(bad.status_code, 200)
        self.assertContains(bad, "invalid or expired")
        code = pyotp.TOTP(self.admin.totp_secret).now()
        good = self.client.post(reverse("accounts:two_factor_verify"), {"code": code})
        self.assertEqual(good.status_code, 302)
        self.assertEqual(good["Location"], reverse("dashboard:home"))
        self.assertEqual(str(self.client.session["_auth_user_id"]), str(self.admin.pk))

    def test_two_factor_verify_page_requires_pending_login(self):
        response = self.client.get(reverse("accounts:two_factor_verify"))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("accounts:login"))

    def test_verify_email_view(self):
        uid = urlsafe_base64_encode(force_bytes(self.employee.pk))
        token = services.make_email_token(self.employee)
        response = self.client.get(reverse("accounts:verify_email", kwargs={"uidb64": uid, "token": token}))
        self.assertEqual(response.status_code, 302)
        self.employee.refresh_from_db()
        self.assertTrue(self.employee.email_verified)
        bad = self.client.get(reverse("accounts:verify_email", kwargs={"uidb64": "MQ", "token": "bad"}), follow=True)
        self.assertContains(bad, "invalid or expired")


class ProfileSecurityAndPasswordTests(AccountTestMixin, TestCase):
    """Profile, security centre, devices, sessions and password flows."""

    def test_profile_requires_login(self):
        response = self.client.get(reverse("accounts:profile"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("/accounts/login/", response["Location"])

    def test_profile_update_changes_fields_and_theme(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse("accounts:profile"), {
            "first_name": "Updated", "last_name": "Name", "phone": "+15550100", "theme": "dark", "timezone": "Europe/Berlin",
        })
        self.assertEqual(response.status_code, 302)
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.first_name, "Updated")
        self.assertEqual(self.admin.theme, "dark")
        self.assertEqual(self.admin.timezone, "Europe/Berlin")
        page = self.client.get(reverse("accounts:profile"))
        self.assertContains(page, "Updated")

    def test_security_page_lists_devices_and_revokes_own_device(self):
        other = User.objects.create_user(email="other@auth.test", password=PASSWORD, first_name="Other", company=self.company)
        foreign = UserDevice.objects.create(user=other, device_id="foreign-device")
        self.client.post(reverse("accounts:login"), {"email": self.admin.email, "password": PASSWORD})
        device = UserDevice.objects.get(user=self.admin)
        page = self.client.get(reverse("accounts:security"))
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "Security")
        self.client.post(reverse("accounts:device_revoke", args=[foreign.pk]))
        foreign.refresh_from_db()
        self.assertTrue(foreign.is_active)
        self.client.post(reverse("accounts:device_revoke", args=[device.pk]))
        device.refresh_from_db()
        self.assertFalse(device.is_active)

    def test_session_revoke(self):
        self.client.post(reverse("accounts:login"), {"email": self.admin.email, "password": PASSWORD})
        second = Client()
        second.post(reverse("accounts:login"), {"email": self.admin.email, "password": PASSWORD})
        current_key = self.client.session.session_key
        other = [s for s in services.user_sessions(self.admin, current_key) if not s["is_current"]]
        self.assertEqual(len(other), 1)
        self.assertEqual(services.revoke_session(self.employee, other[0]["key"]), False)
        response = self.client.post(reverse("accounts:session_revoke"), {"session_key": other[0]["key"]})
        self.assertEqual(response.status_code, 302)
        self.assertFalse([s for s in services.user_sessions(self.admin, current_key) if not s["is_current"]])
        blocked = self.client.post(reverse("accounts:session_revoke"), {"session_key": current_key}, follow=True)
        self.assertContains(blocked, "Use Logout to end your current session.")
        self.assertTrue([s for s in services.user_sessions(self.admin, current_key) if s["is_current"]])

    def test_password_change(self):
        self.client.force_login(self.admin)
        page = self.client.get(reverse("accounts:password_change"))
        self.assertEqual(page.status_code, 200)
        response = self.client.post(reverse("accounts:password_change"), {
            "old_password": PASSWORD, "new_password1": NEW_PASSWORD, "new_password2": NEW_PASSWORD,
        })
        self.assertEqual(response.status_code, 302)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.check_password(NEW_PASSWORD))

    def test_password_reset_web_flow(self):
        response = self.client.post(reverse("accounts:password_reset"), {"email": self.admin.email})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("accounts:password_reset_done"))
        self.assertEqual(len(mail.outbox), 1)
        match = re.search(r"/accounts/password-reset/[^/\s]+/[^/\s]+/", mail.outbox[0].body)
        self.assertIsNotNone(match)
        link = self.client.get(match.group(0))
        self.assertEqual(link.status_code, 302)
        set_password_url = link["Location"]
        response = self.client.post(set_password_url, {"new_password1": NEW_PASSWORD, "new_password2": NEW_PASSWORD})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("accounts:password_reset_complete"))
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.check_password(NEW_PASSWORD))

    def test_team_member_module_creates_company_user(self):
        self.client.force_login(self.admin)
        page = self.client.get(reverse("accounts_users_list"))
        self.assertContains(page, self.admin.email)
        response = self.client.post(reverse("accounts_users_create"), {
            "email": "teammate@auth.test", "first_name": "Team", "last_name": "Mate", "phone": "",
            "role": self.admin_role.pk, "is_active": "on", "password": PASSWORD,
        })
        self.assertEqual(response.status_code, 302)
        created = User.objects.get(email="teammate@auth.test")
        self.assertEqual(created.company, self.company)
        self.assertTrue(created.check_password(PASSWORD))
        self.assertEqual(self.client.post(reverse("accounts_users_create"), {
            "email": self.admin.email, "first_name": "Dup", "last_name": "", "phone": "",
            "role": self.admin_role.pk, "is_active": "on", "password": PASSWORD,
        }).status_code, 200)


class AuthAPITests(AccountTestMixin, TestCase):
    """REST auth endpoints: register, login, 2FA, password reset and sessions."""

    def setUp(self):
        super().setUp()
        cache.clear()
        self.api = APIClient()

    def _auth(self):
        response = self.api.post("/api/v1/auth/login/", {"email": self.admin.email, "password": PASSWORD}, format="json")
        self.assertEqual(response.status_code, 200)
        self.api.credentials(HTTP_AUTHORIZATION=f"Bearer {response.json()['access']}")
        return response.json()

    def test_register_endpoint(self):
        response = self.api.post("/api/v1/auth/register/", {
            "email": "apireg@newco.test", "password": PASSWORD, "first_name": "Api", "last_name": "Reg", "company_name": "Api Co",
        }, format="json")
        self.assertEqual(response.status_code, 201, response.content)
        self.assertIn("access", response.json())
        self.assertEqual(response.json()["user"]["email"], "apireg@newco.test")
        duplicate = self.api.post("/api/v1/auth/register/", {"email": "apireg@newco.test", "password": PASSWORD}, format="json")
        self.assertEqual(duplicate.status_code, 400)
        weak = self.api.post("/api/v1/auth/register/", {"email": "weak@newco.test", "password": "abc"}, format="json")
        self.assertEqual(weak.status_code, 400)

    def test_login_validation_errors(self):
        response = self.api.post("/api/v1/auth/login/", {"email": "", "password": ""}, format="json")
        self.assertEqual(response.status_code, 401)
        none = self.api.post("/api/v1/auth/login/", {}, format="json")
        self.assertEqual(none.status_code, 401)

    @override_settings(LOGIN_MAX_FAILURES=2)
    def test_login_endpoint_lockout_returns_423(self):
        for _ in range(2):
            self.api.post("/api/v1/auth/login/", {"email": self.admin.email, "password": "wrong"}, format="json")
        response = self.api.post("/api/v1/auth/login/", {"email": self.admin.email, "password": PASSWORD}, format="json")
        self.assertEqual(response.status_code, 423)
        self.assertTrue(response.json()["locked"])

    def test_two_factor_api_login_and_setup(self):
        self._auth()
        setup = self.api.get("/api/v1/auth/2fa/setup/")
        self.assertEqual(setup.status_code, 200)
        secret = setup.json()["secret"]
        code = pyotp.TOTP(secret).now()
        enabled = self.api.post("/api/v1/auth/2fa/setup/", {"code": code}, format="json")
        self.assertEqual(enabled.status_code, 200)
        self.assertTrue(enabled.json()["enabled"])
        api = APIClient()
        challenge = api.post("/api/v1/auth/login/", {"email": self.admin.email, "password": PASSWORD}, format="json")
        self.assertEqual(challenge.status_code, 202)
        self.assertTrue(challenge.json()["two_factor_required"])
        bad = api.post("/api/v1/auth/2fa/login/", {"challenge": challenge.json()["challenge"], "code": "000000"}, format="json")
        self.assertEqual(bad.status_code, 400)
        good = api.post("/api/v1/auth/2fa/login/", {"challenge": challenge.json()["challenge"], "code": pyotp.TOTP(secret).now()}, format="json")
        self.assertEqual(good.status_code, 200)
        self.assertIn("access", good.json())
        invalid = api.post("/api/v1/auth/2fa/login/", {"challenge": "bad", "code": code}, format="json")
        self.assertEqual(invalid.status_code, 400)
        wrong = self.api.delete("/api/v1/auth/2fa/setup/", {"password": "wrong"}, format="json")
        self.assertEqual(wrong.status_code, 400)
        disabled = self.api.delete("/api/v1/auth/2fa/setup/", {"password": PASSWORD}, format="json")
        self.assertEqual(disabled.status_code, 200)
        self.assertFalse(disabled.json()["enabled"])

    def test_password_change_and_reset_api(self):
        self._auth()
        bad = self.api.post("/api/v1/auth/password/change/", {"old_password": "wrong", "new_password": NEW_PASSWORD}, format="json")
        self.assertEqual(bad.status_code, 400)
        good = self.api.post("/api/v1/auth/password/change/", {"old_password": PASSWORD, "new_password": NEW_PASSWORD}, format="json")
        self.assertEqual(good.status_code, 200)
        self.admin.refresh_from_db()
        anonymous = APIClient()
        requested = anonymous.post("/api/v1/auth/password/reset/", {"email": self.admin.email}, format="json")
        self.assertEqual(requested.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        uid = urlsafe_base64_encode(force_bytes(self.admin.pk))
        token = default_token_generator.make_token(self.admin)
        bad_token = anonymous.post("/api/v1/auth/password/reset/confirm/", {"uid": uid, "token": "bad", "new_password": PASSWORD}, format="json")
        self.assertEqual(bad_token.status_code, 400)
        confirmed = anonymous.post("/api/v1/auth/password/reset/confirm/", {"uid": uid, "token": token, "new_password": PASSWORD}, format="json")
        self.assertEqual(confirmed.status_code, 200)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.check_password(PASSWORD))

    def test_email_verify_login_history_devices_and_sessions_api(self):
        self._auth()
        token = services.make_email_token(self.employee)
        uid = urlsafe_base64_encode(force_bytes(self.employee.pk))
        anonymous = APIClient()
        verified = anonymous.post("/api/v1/auth/email/verify/", {"uid": uid, "token": token}, format="json")
        self.assertEqual(verified.status_code, 200)
        self.employee.refresh_from_db()
        self.assertTrue(self.employee.email_verified)
        invalid = anonymous.post("/api/v1/auth/email/verify/", {"uid": uid, "token": "bad"}, format="json")
        self.assertEqual(invalid.status_code, 400)
        history = self.api.get("/api/v1/auth/login-history/")
        self.assertEqual(history.status_code, 200)
        self.assertTrue(any(row["success"] for row in history.json()))
        devices = self.api.get("/api/v1/accounts/devices/")
        self.assertEqual(devices.status_code, 200)
        device = UserDevice.objects.get(user=self.admin)
        revoked = self.api.delete(f"/api/v1/accounts/devices/{device.pk}/")
        self.assertEqual(revoked.status_code, 204)
        device.refresh_from_db()
        self.assertFalse(device.is_active)
        sessions = self.api.get("/api/v1/auth/sessions/")
        self.assertEqual(sessions.status_code, 200)
        missing = self.api.delete("/api/v1/auth/sessions/", {"session_key": "does-not-exist"}, format="json")
        self.assertEqual(missing.status_code, 404)

    def test_me_endpoint_updates_theme(self):
        self._auth()
        me = self.api.patch("/api/v1/auth/me/", {"theme": "dark"}, format="json")
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.json()["theme"], "dark")
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.theme, "dark")

    def test_team_member_api_scopes_to_company(self):
        self._auth()
        created = self.api.post("/api/v1/accounts/users/", {
            "email": "apiuser@auth.test", "first_name": "Api", "last_name": "User", "role": self.admin_role.pk, "password": PASSWORD,
        }, format="json")
        self.assertEqual(created.status_code, 201, created.content)
        self.assertEqual(created.json()["company"], self.company.pk)
        no_password = self.api.post("/api/v1/accounts/users/", {"email": "nopass@auth.test", "first_name": "No", "role": self.admin_role.pk}, format="json")
        self.assertEqual(no_password.status_code, 400)


class GoogleSignInTests(AccountTestMixin, TestCase):
    """Google OAuth sign-in and plan selection."""

    def setUp(self):
        super().setUp()
        cache.clear()

    @override_settings(GOOGLE_CLIENT_ID="test-google-id", GOOGLE_CLIENT_SECRET="test-google-secret")
    def test_login_page_shows_google_button_when_configured(self):
        response = self.client.get(reverse("accounts:login"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Sign in with Google")

    @override_settings(GOOGLE_CLIENT_ID="", GOOGLE_CLIENT_SECRET="")
    def test_login_page_hides_google_button_when_not_configured(self):
        response = self.client.get(reverse("accounts:login"))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Sign in with Google")

    @override_settings(GOOGLE_CLIENT_ID="test-google-id", GOOGLE_CLIENT_SECRET="test-google-secret")
    def test_google_login_redirects_to_google_consent(self):
        response = self.client.get(reverse("accounts:google_login"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("accounts.google.com", response["Location"])

    @override_settings(GOOGLE_CLIENT_ID="test-google-id", GOOGLE_CLIENT_SECRET="test-google-secret")
    def test_google_callback_rejects_bad_state(self):
        response = self.client.get(reverse("accounts:google_callback"), {"state": "bad", "code": "x"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("accounts:login"))

    @override_settings(GOOGLE_CLIENT_ID="test-google-id", GOOGLE_CLIENT_SECRET="test-google-secret")
    @patch("apps.accounts.views.google_fetch_userinfo")
    @patch("apps.accounts.views.google_exchange_code")
    def test_google_callback_new_user_goes_to_plan(self, mock_exchange, mock_userinfo):
        mock_exchange.return_value = {"access_token": "tok"}
        mock_userinfo.return_value = {
            "email": "newgoogle@test.com",
            "email_verified": True,
            "given_name": "Neo",
            "family_name": "User",
        }
        session = self.client.session
        session["google_oauth_state"] = "state-xyz"
        session.save()
        response = self.client.get(reverse("accounts:google_callback"), {"state": "state-xyz", "code": "code-xyz"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("accounts:google_plan"))
        self.assertEqual(self.client.session.get("google_pending_user", {}).get("email"), "newgoogle@test.com")

    @override_settings(GOOGLE_CLIENT_ID="test-google-id", GOOGLE_CLIENT_SECRET="test-google-secret")
    def test_google_plan_requires_pending_user(self):
        response = self.client.get(reverse("accounts:google_plan"))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("accounts:login"))

    @override_settings(GOOGLE_CLIENT_ID="test-google-id", GOOGLE_CLIENT_SECRET="test-google-secret")
    def test_google_plan_creates_user_and_honours_next(self):
        from apps.billing.models import Plan

        Plan.ensure_defaults()
        plan = Plan.default()
        session = self.client.session
        session["google_pending_user"] = {"email": "newgoogle2@test.com", "first_name": "Neo", "last_name": "User"}
        session["google_oauth_next"] = "/accounts/profile/"
        session.save()
        response = self.client.post(reverse("accounts:google_plan"), {"plan": plan.pk, "cycle": "monthly"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], "/accounts/profile/")
        user = User.objects.get(email="newgoogle2@test.com")
        self.assertEqual(user.company.name, "Neo's Company")
        self.assertTrue(user.email_verified)
        self.assertEqual(str(self.client.session["_auth_user_id"]), str(user.pk))

    @override_settings(GOOGLE_CLIENT_ID="test-google-id", GOOGLE_CLIENT_SECRET="test-google-secret")
    @patch("apps.accounts.views.google_fetch_userinfo")
    @patch("apps.accounts.views.google_exchange_code")
    def test_google_callback_existing_user_logs_in(self, mock_exchange, mock_userinfo):
        mock_exchange.return_value = {"access_token": "tok"}
        mock_userinfo.return_value = {
            "email": self.admin.email,
            "email_verified": True,
            "given_name": "Ada",
            "family_name": "Admin",
        }
        session = self.client.session
        session["google_oauth_state"] = "state-abc"
        session.save()
        response = self.client.get(reverse("accounts:google_callback"), {"state": "state-abc", "code": "code-abc"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("dashboard:home"))
        self.assertEqual(str(self.client.session["_auth_user_id"]), str(self.admin.pk))
