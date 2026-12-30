"""Web views for authentication, 2FA, profile, devices and sessions."""

import secrets

from django.contrib import messages
from django.contrib.auth import logout as auth_logout
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import (
    PasswordChangeView as DjangoPasswordChangeView,
    PasswordResetCompleteView,
    PasswordResetConfirmView,
    PasswordResetDoneView,
    PasswordResetView,
)
from django.http import HttpResponseRedirect
from django.shortcuts import redirect, render
from django.urls import reverse, reverse_lazy
from django.views import View
from django.views.generic import FormView, TemplateView

from apps.core.crud import style_form
from apps.core.exceptions import BusinessRuleError
from apps.accounts.services import (
    google_configured,
    google_authorization_url,
    google_exchange_code,
    google_fetch_userinfo,
)

from .forms import GooglePlanForm, LoginForm, ProfileForm, RegisterForm, TwoFactorCodeForm, TwoFactorLoginForm, TwoFactorPasswordForm
from .models import User, UserDevice
from .services import (
    authenticate_with_policy,
    bind_device_cookie,
    complete_login,
    generate_totp_secret,
    new_captcha,
    qr_for_totp,
    recent_failures,
    register_user,
    revoke_session,
    user_sessions,
    verify_email_token,
    verify_totp,
)


class RegisterView(FormView):
    """Self-service registration: creates a company and its Administrator."""

    template_name = "accounts/register.html"
    form_class = RegisterForm

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect("dashboard:home")
        return super().dispatch(request, *args, **kwargs)

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        style_form(form)
        return form

    def form_valid(self, form):
        data = form.cleaned_data
        try:
            register_user(
                email=data["email"],
                password=data["password1"],
                first_name=data["first_name"],
                last_name=data["last_name"],
                company_name=data["company_name"],
                plan=data.get("plan"),
                cycle=data.get("cycle") or "monthly",
                request=self.request,
            )
        except (ValueError, BusinessRuleError) as exc:
            form.add_error(None, str(exc))
            return self.form_invalid(form)
        messages.success(self.request, "Account created. Check your email for the verification link, then sign in.")
        return HttpResponseRedirect(reverse("accounts:login"))

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        from django.conf import settings

        context["google_enabled"] = bool(getattr(settings, "GOOGLE_CLIENT_ID", "") and getattr(settings, "GOOGLE_CLIENT_SECRET", ""))
        from apps.billing.models import Plan

        Plan.ensure_defaults()
        context["plans"] = Plan.objects.filter(is_active=True).order_by("sort_order", "monthly_price", "name")
        context["trial_days"] = settings.BILLING_TRIAL_DAYS
        return context


def verify_email(request, uidb64, token):
    """Verify an email address from the signed link."""
    user = verify_email_token(uidb64, token)
    if user is None:
        messages.error(request, "The verification link is invalid or expired.")
    else:
        messages.success(request, "Your email address is verified. You can sign in now.")
    return redirect("accounts:login")


class LoginView(FormView):
    """Email/password login with lockout, CAPTCHA and 2FA step."""

    template_name = "accounts/login.html"
    form_class = LoginForm

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect("dashboard:home")
        return super().dispatch(request, *args, **kwargs)

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        style_form(form)
        return form

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        from django.conf import settings

        context["google_enabled"] = bool(getattr(settings, "GOOGLE_CLIENT_ID", "") and getattr(settings, "GOOGLE_CLIENT_SECRET", ""))
        if "captcha" not in context:
            from .services import client_ip

            if recent_failures("", client_ip(self.request)) >= 3:
                context["captcha"] = new_captcha()
            else:
                context["captcha"] = None
        return context

    def form_valid(self, form):
        data = form.cleaned_data
        result = authenticate_with_policy(
            self.request,
            email=data["email"],
            password=data["password"],
            captcha_token=data.get("captcha_token", ""),
            captcha_answer=data.get("captcha_answer", ""),
        )
        if result.locked:
            form.add_error(None, result.error)
            return self.form_invalid(form)
        if not result.ok:
            context = self.get_context_data(form=form)
            context["captcha"] = result.captcha
            form.add_error(None, result.error)
            if result.captcha:
                form.data = form.data.copy()
                form.data["captcha_token"] = result.captcha["captcha_token"]
            return render(self.request, self.template_name, context)
        user = result.user
        if result.two_factor_required:
            self.request.session["pending_2fa_user_id"] = user.pk
            self.request.session["pending_2fa_remember"] = bool(data.get("remember_me"))
            return redirect("accounts:two_factor_verify")
        device = complete_login(self.request, user, remember_me=bool(data.get("remember_me")))
        messages.success(self.request, f"Welcome back, {user.get_full_name() or user.email}.")
        next_url = self.request.POST.get("next") or self.request.GET.get("next")
        if not next_url or not next_url.startswith("/"):
            next_url = reverse("dashboard:home")
        response = HttpResponseRedirect(next_url)
        return bind_device_cookie(response, device)


class GoogleLoginView(View):
    """Start Google OAuth sign-in."""

    def get(self, request):
        if not google_configured():
            messages.error(request, "Google sign-in is not configured.")
            return redirect("accounts:login")
        state = secrets.token_urlsafe(32)
        request.session["google_oauth_state"] = state
        request.session["google_oauth_next"] = request.GET.get("next") or ""
        return redirect(google_authorization_url(request, state))


class GoogleCallbackView(View):
    """Handle the Google OAuth callback."""

    def get(self, request):
        if request.GET.get("error"):
            messages.error(request, "Google sign-in was cancelled or failed.")
            return redirect("accounts:login")
        state = request.GET.get("state", "")
        if not state or state != request.session.pop("google_oauth_state", None):
            messages.error(request, "Invalid sign-in state. Try again.")
            return redirect("accounts:login")
        code = request.GET.get("code")
        if not code:
            messages.error(request, "Missing authorization code.")
            return redirect("accounts:login")
        try:
            tokens = google_exchange_code(request, code)
            userinfo = google_fetch_userinfo(tokens.get("access_token", ""))
        except Exception:
            messages.error(request, "Could not complete Google sign-in.")
            return redirect("accounts:login")
        email = (userinfo.get("email") or "").strip().lower()
        if not email or not userinfo.get("email_verified"):
            messages.error(request, "Google account email is not verified.")
            return redirect("accounts:login")
        from .models import User
        from .services import complete_login, register_user

        user = User.objects.filter(email__iexact=email).first()
        if user is None:
            first_name = (userinfo.get("given_name") or email.split("@")[0])[:80]
            last_name = (userinfo.get("family_name") or "")[:80]
            request.session["google_pending_user"] = {
                "email": email,
                "first_name": first_name,
                "last_name": last_name,
            }
            return redirect("accounts:google_plan")
        if not getattr(user, "is_active", True):
            messages.error(request, "This account is disabled.")
            return redirect("accounts:login")
        if getattr(user, "is_locked", False):
            messages.error(request, "This account is temporarily locked. Try again later.")
            return redirect("accounts:login")
        if user.two_factor_enabled:
            request.session["pending_2fa_user_id"] = user.pk
            request.session["pending_2fa_remember"] = True
            return redirect("accounts:two_factor_verify")
        device = complete_login(request, user, remember_me=True)
        messages.success(request, f"Welcome back, {user.get_full_name() or user.email}.")
        next_url = request.session.pop("google_oauth_next", "") or request.GET.get("next") or ""
        if not next_url or not next_url.startswith("/"):
            next_url = reverse("dashboard:home")
        response = HttpResponseRedirect(next_url)
        return bind_device_cookie(response, device)


class GooglePlanView(FormView):
    """Let a new Google user choose a plan before the account is created."""

    template_name = "accounts/google_plan.html"
    form_class = GooglePlanForm

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect("dashboard:home")
        if not request.session.get("google_pending_user"):
            messages.info(request, "Sign in with Google first.")
            return redirect("accounts:login")
        return super().dispatch(request, *args, **kwargs)

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        style_form(form)
        return form

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        from django.conf import settings

        from apps.billing.models import Plan

        Plan.ensure_defaults()
        context["plans"] = Plan.objects.filter(is_active=True).order_by("sort_order", "monthly_price", "name")
        context["trial_days"] = settings.BILLING_TRIAL_DAYS
        pending = self.request.session.get("google_pending_user") or {}
        context["pending_name"] = pending.get("first_name") or pending.get("email")
        return context

    def form_valid(self, form):
        pending = self.request.session.pop("google_pending_user", None)
        if not pending:
            messages.error(self.request, "Your Google sign-in session expired. Try again.")
            return redirect("accounts:login")
        data = form.cleaned_data
        password = secrets.token_urlsafe(32)
        try:
            from apps.billing.models import Plan

            Plan.ensure_defaults()
            user = register_user(
                email=pending["email"],
                password=password,
                first_name=pending.get("first_name", ""),
                last_name=pending.get("last_name", ""),
                company_name=f"{pending.get('first_name') or pending['email'].split('@')[0]}'s Company",
                verified=True,
                plan=data.get("plan"),
                cycle=data.get("cycle") or "monthly",
                request=self.request,
            )
        except (ValueError, BusinessRuleError) as exc:
            messages.error(self.request, str(exc))
            self.request.session["google_pending_user"] = pending
            return redirect("accounts:google_plan")
        if user.two_factor_enabled:
            self.request.session["pending_2fa_user_id"] = user.pk
            self.request.session["pending_2fa_remember"] = True
            return redirect("accounts:two_factor_verify")
        device = complete_login(self.request, user, remember_me=True)
        messages.success(self.request, f"Welcome, {user.get_full_name() or user.email}.")
        next_url = self.request.session.pop("google_oauth_next", "") or self.request.GET.get("next") or ""
        if not next_url or not next_url.startswith("/"):
            next_url = reverse("dashboard:home")
        response = HttpResponseRedirect(next_url)
        return bind_device_cookie(response, device)


class TwoFactorLoginView(FormView):
    """Second login step: verify the TOTP code for users with 2FA enabled."""

    template_name = "accounts/two_factor_verify.html"
    form_class = TwoFactorLoginForm

    def dispatch(self, request, *args, **kwargs):
        self.pending_user = User.objects.filter(pk=request.session.get("pending_2fa_user_id"), is_active=True).first()
        if self.pending_user is None:
            messages.info(request, "Sign in with your password first.")
            return redirect("accounts:login")
        return super().dispatch(request, *args, **kwargs)

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        style_form(form)
        return form

    def form_valid(self, form):
        code = form.cleaned_data["code"]
        user = self.pending_user
        if not verify_totp(user.totp_secret, code):
            form.add_error("code", "The code is invalid or expired.")
            return self.form_invalid(form)
        remember = bool(form.cleaned_data.get("remember_me") or self.request.session.get("pending_2fa_remember"))
        self.request.session.pop("pending_2fa_user_id", None)
        self.request.session.pop("pending_2fa_remember", None)
        device = complete_login(self.request, user, remember_me=remember)
        messages.success(self.request, "Two-factor authentication complete.")
        response = HttpResponseRedirect(reverse("dashboard:home"))
        return bind_device_cookie(response, device)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["pending_email"] = self.pending_user.email
        return context


class LogoutView(View):
    """Log out and return to the login page."""

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            auth_logout(request)
            messages.info(request, "You have been signed out.")
        return redirect("accounts:login")


class TwoFactorSetupView(LoginRequiredMixin, View):
    """Enable or disable TOTP two-factor authentication."""

    template_name = "accounts/two_factor_setup.html"

    def get(self, request):
        user = request.user
        if not user.totp_secret:
            user.totp_secret = generate_totp_secret()
            user.save(update_fields=["totp_secret"])
        code_form = TwoFactorCodeForm()
        style_form(code_form)
        password_form = TwoFactorPasswordForm()
        style_form(password_form)
        context = {
            "qr": qr_for_totp(user, user.totp_secret),
            "secret": user.totp_secret,
            "code_form": code_form,
            "password_form": password_form,
        }
        return render(request, self.template_name, context)

    def post(self, request):
        user = request.user
        action = request.POST.get("action", "enable")
        if action == "enable":
            form = TwoFactorCodeForm(request.POST)
            if form.is_valid() and verify_totp(user.totp_secret, form.cleaned_data["code"]):
                user.two_factor_enabled = True
                user.save(update_fields=["two_factor_enabled"])
                messages.success(request, "Two-factor authentication is enabled.")
            else:
                messages.error(request, "The authenticator code is invalid.")
        elif action == "disable":
            form = TwoFactorPasswordForm(request.POST)
            if form.is_valid() and user.check_password(form.cleaned_data["password"]):
                user.two_factor_enabled = False
                user.save(update_fields=["two_factor_enabled"])
                messages.success(request, "Two-factor authentication is disabled.")
            else:
                messages.error(request, "The password is incorrect.")
        elif action == "regenerate":
            user.totp_secret = generate_totp_secret()
            user.save(update_fields=["totp_secret"])
            messages.info(request, "A new secret was generated. Scan it before enabling 2FA.")
        return redirect("accounts:two_factor_setup")


class ProfileView(LoginRequiredMixin, FormView):
    """Self-service profile page."""

    template_name = "accounts/profile.html"
    form_class = ProfileForm

    def get_initial(self):
        return {
            "first_name": self.request.user.first_name,
            "last_name": self.request.user.last_name,
            "phone": self.request.user.phone,
            "theme": self.request.user.theme,
            "timezone": self.request.user.timezone,
            "email": self.request.user.email,
        }

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        form.instance = self.request.user
        form.fields["email"].disabled = True
        style_form(form)
        return form

    def form_valid(self, form):
        user = self.request.user
        for field in ["first_name", "last_name", "phone", "theme", "timezone"]:
            setattr(user, field, form.cleaned_data[field])
        if form.cleaned_data.get("avatar"):
            user.avatar = form.cleaned_data["avatar"]
        user.save()
        messages.success(self.request, "Profile updated.")
        return redirect("accounts:profile")


class SecurityView(LoginRequiredMixin, TemplateView):
    """Security centre: devices, active sessions and login history."""

    template_name = "accounts/security.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        context["devices"] = UserDevice.objects.filter(user=user).order_by("-last_active")
        context["sessions"] = user_sessions(user, self.request.session.session_key)
        context["attempts"] = user.login_attempts.all()[:25]
        return context


class TwoFactorRequiredMixin(LoginRequiredMixin):
    """Base mixin for security actions."""


class DeviceRevokeView(LoginRequiredMixin, View):
    """Revoke a device."""

    def post(self, request, pk):
        updated = UserDevice.objects.filter(pk=pk, user=request.user).update(is_active=False)
        messages.success(request, "Device revoked." if updated else "Device not found.")
        return redirect("accounts:security")


class SessionRevokeView(LoginRequiredMixin, View):
    """Revoke a session by key."""

    def post(self, request):
        key = request.POST.get("session_key", "")
        if key == request.session.session_key:
            messages.warning(request, "Use Logout to end your current session.")
        elif revoke_session(request.user, key):
            messages.success(request, "Session revoked.")
        else:
            messages.error(request, "Session not found.")
        return redirect("accounts:security")


class PasswordChangeView(LoginRequiredMixin, DjangoPasswordChangeView):
    """Change password while signed in."""

    template_name = "accounts/password_change.html"
    success_url = reverse_lazy("accounts:security")

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        style_form(form)
        return form

    def form_valid(self, form):
        messages.success(self.request, "Password updated.")
        return super().form_valid(form)


class CustomPasswordResetView(PasswordResetView):
    """Request a password reset email."""

    template_name = "accounts/password_reset_form.html"
    email_template_name = "accounts/password_reset_email.html"
    subject_template_name = "accounts/password_reset_subject.txt"
    success_url = reverse_lazy("accounts:password_reset_done")

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        style_form(form)
        return form


class CustomPasswordResetDoneView(PasswordResetDoneView):
    template_name = "accounts/password_reset_done.html"


class CustomPasswordResetConfirmView(PasswordResetConfirmView):
    template_name = "accounts/password_reset_confirm.html"
    success_url = reverse_lazy("accounts:password_reset_complete")

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        style_form(form)
        return form


class CustomPasswordResetCompleteView(PasswordResetCompleteView):
    template_name = "accounts/password_reset_complete.html"


def save_team_member(form, request):
    """Create or update a team member via the generic user module."""
    user = form.save(commit=False)
    password = form.cleaned_data.get("password")
    if user.pk is None:
        if request.company is None:
            raise BusinessRuleError("No active company. Select a company before creating users.")
        user.company = request.company
        user.email_verified = True
        user.set_password(password or secrets.token_urlsafe(16))
    elif password:
        user.set_password(password)
        user.must_change_password = True
    # Enforce the company plan seat limit before saving a new or reactivated user.
    from apps.billing.services import ensure_seat_available

    previous = User.objects.filter(pk=user.pk).only("is_active", "company_id", "is_superuser").first() if user.pk else None
    target_company = user.company if previous is not None else request.company
    was_active = bool(previous and previous.is_active and not previous.is_superuser)
    will_be_active = bool(user.is_active and not user.is_superuser)
    moved_company = bool(previous is not None and previous.company_id != getattr(target_company, "pk", None))
    if will_be_active and target_company is not None and ((previous is None) or (not was_active) or moved_company):
        exclude = previous if (previous is not None and not moved_company) else None
        ensure_seat_available(target_company, exclude_user=exclude)
    user.save()
    return user
