"""Authentication services: registration, login policy, CAPTCHA, 2FA, devices and tokens."""

import hashlib
import json
import secrets
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass
from datetime import timedelta

import pyotp
from django.conf import settings
from django.contrib.auth import authenticate, login
from django.core import signing
from django.core.cache import cache
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode

from apps.core.utils import qr_code_data_uri

from .models import LoginAttempt, Role, User, UserDevice

FAILURE_WINDOW_MINUTES = 30


# ---------------------------------------------------------------- roles ----
def ensure_roles():
    """Create the built-in roles if they do not exist."""
    return Role.ensure_defaults()


# ------------------------------------------------------------- helpers ----
def client_ip(request) -> str | None:
    """Return the best-effort client IP address for a request."""
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    ip = forwarded.split(",")[0].strip() if forwarded else request.META.get("REMOTE_ADDR")
    return ip or None


def record_login_attempt(request, email: str, user=None, success: bool = False, reason: str = "") -> LoginAttempt:
    """Persist a login attempt for auditing and lockout counting."""
    return LoginAttempt.objects.create(
        email=(email or "")[:254].lower(),
        user=user,
        ip_address=client_ip(request),
        user_agent=(request.META.get("HTTP_USER_AGENT", "") or "")[:300],
        success=success,
        reason=reason[:120],
    )


def recent_failures(email: str, ip: str | None) -> int:
    """Count recent failed logins for an email or IP inside the failure window."""
    since = timezone.now() - timedelta(minutes=FAILURE_WINDOW_MINUTES)
    condition = Q(email__iexact=(email or "").strip().lower())
    if ip:
        condition |= Q(ip_address=ip)
    return LoginAttempt.objects.filter(condition, success=False, created_at__gte=since).count()


# ------------------------------------------------------------- CAPTCHA ----
def new_captcha() -> dict:
    """Create a self-hosted arithmetic CAPTCHA and store the answer in cache."""
    left = secrets.randbelow(8) + 2
    right = secrets.randbelow(8) + 2
    token = secrets.token_urlsafe(16)
    cache.set(f"captcha:{token}", str(left + right), 300)
    return {"captcha_token": token, "captcha_question": f"What is {left} + {right}?"}


def verify_captcha(token: str | None, answer: str | None) -> bool:
    """Validate a CAPTCHA answer. Tokens are single use."""
    if not token:
        return False
    stored = cache.get(f"captcha:{token}")
    cache.delete(f"captcha:{token}")
    return bool(stored) and str(answer or "").strip() == str(stored)


# --------------------------------------------------------------- login ----
@dataclass
class LoginResult:
    """Outcome of a credential check."""

    ok: bool = False
    user: User | None = None
    error: str = ""
    locked: bool = False
    two_factor_required: bool = False
    captcha: dict | None = None


def authenticate_with_policy(request, email: str, password: str, captcha_token: str = "", captcha_answer: str = "") -> LoginResult:
    """Authenticate credentials enforcing lockout, CAPTCHA and 2FA policy."""
    email = (email or "").strip().lower()
    ip = client_ip(request)
    if not email or not password:
        return LoginResult(error="Enter your email and password.")
    user = User.objects.filter(email__iexact=email).first()
    if user is not None and user.is_locked:
        record_login_attempt(request, email, user, False, "locked")
        return LoginResult(error="This account is temporarily locked. Try again later.", locked=True)
    failures = recent_failures(email, ip)
    if failures >= settings.CAPTCHA_AFTER_FAILURES and not verify_captcha(captcha_token, captcha_answer):
        record_login_attempt(request, email, user, False, "captcha_required")
        return LoginResult(
            error="Please solve the CAPTCHA challenge.",
            captcha=new_captcha(),
        )
    authenticated = authenticate(request, username=email, password=password)
    if authenticated is None:
        record_login_attempt(request, email, user, False, "invalid_credentials")
        if user is not None:
            user.failed_login_count = (user.failed_login_count or 0) + 1
            if user.failed_login_count >= settings.LOGIN_MAX_FAILURES:
                user.locked_until = timezone.now() + timedelta(minutes=settings.LOGIN_LOCKOUT_MINUTES)
                user.failed_login_count = 0
            user.save(update_fields=["failed_login_count", "locked_until"])
            if user.is_locked:
                return LoginResult(error="Too many failed attempts. The account is locked for a while.", locked=True)
        failures_after = recent_failures(email, ip)
        captcha = new_captcha() if failures_after >= settings.CAPTCHA_AFTER_FAILURES else None
        return LoginResult(error="Invalid email or password.", captcha=captcha)
    user = authenticated
    record_login_attempt(request, email, user, True, "password")
    if user.failed_login_count or user.locked_until:
        user.failed_login_count = 0
        user.locked_until = None
        user.save(update_fields=["failed_login_count", "locked_until"])
    if user.two_factor_enabled:
        return LoginResult(ok=True, user=user, two_factor_required=True)
    return LoginResult(ok=True, user=user)


def complete_login(request, user: User, remember_me: bool = False) -> UserDevice:
    """Create the session for a fully authenticated user and register the device."""
    login(request, user, backend="apps.accounts.backends.EmailBackend")
    request.session["last_activity"] = timezone.now().timestamp()
    request.session["login_ip"] = client_ip(request) or ""
    request.session["login_ua"] = (request.META.get("HTTP_USER_AGENT", "") or "")[:200]
    if remember_me:
        request.session.set_expiry(settings.SESSION_REMEMBER_DAYS * 86400)
    else:
        request.session.set_expiry(0)
    return register_device(request, user)


def register_device(request, user: User) -> UserDevice:
    """Create or refresh the device row for the current browser."""
    device_id = request.COOKIES.get("erp_device") or ""
    if not device_id or len(device_id) > 64:
        device_id = uuid.uuid4().hex
    existing = UserDevice.objects.filter(device_id=device_id).first()
    if existing is not None and existing.user_id != user.pk and existing.is_active:
        device_id = uuid.uuid4().hex
    ua = (request.META.get("HTTP_USER_AGENT", "") or "")[:300]
    device, _ = UserDevice.objects.update_or_create(
        device_id=device_id,
        defaults={
            "user": user,
            "user_agent": ua,
            "ip_address": client_ip(request),
            "is_active": True,
            "last_active": timezone.now(),
            "name": (ua.split(")")[0][:110] if ua else "Unknown device"),
        },
    )
    return device


def bind_device_cookie(response, device: UserDevice):
    """Attach the device cookie to a response."""
    response.set_cookie(
        "erp_device",
        device.device_id,
        max_age=settings.SESSION_REMEMBER_DAYS * 86400,
        httponly=True,
        samesite="Lax",
        secure=not settings.DEBUG,
    )
    return response


# ----------------------------------------------------------- email verify ----
def make_email_token(user: User) -> str:
    """Sign a timestamped email verification token."""
    return signing.TimestampSigner(salt="erp-email-verify").sign(force_str(user.pk))


def send_verification_email(request, user: User) -> None:
    """Send the account verification link by email."""
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = make_email_token(user)
    path = reverse("accounts:verify_email", kwargs={"uidb64": uid, "token": token})
    link = request.build_absolute_uri(path) if request is not None else f"{settings.SITE_URL}{path}"
    send_mail(
        subject="Verify your email address",
        message=f"Hello {user.first_name or user.email},\n\nVerify your email address by opening this link:\n{link}\n\nIf you did not create this account, ignore this email.",
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
        fail_silently=False,
    )


def verify_email_token(uidb64: str, token: str) -> User | None:
    """Return the verified user for a valid token, otherwise None."""
    try:
        uid = force_str(urlsafe_base64_decode(uidb64))
        user = User.objects.get(pk=uid)
    except (TypeError, ValueError, OverflowError, User.DoesNotExist):
        return None
    try:
        value = signing.TimestampSigner(salt="erp-email-verify").unsign(token, max_age=60 * 60 * 72)
    except signing.BadSignature:
        return None
    if force_str(user.pk) != value:
        return None
    if not user.email_verified:
        user.email_verified = True
        user.save(update_fields=["email_verified"])
    return user


# ---------------------------------------------------------------- 2FA ----
def generate_totp_secret() -> str:
    """Return a new base32 TOTP secret."""
    return pyotp.random_base32()


def totp_uri(user: User, secret: str) -> str:
    """Return the otpauth provisioning URI for an authenticator app."""
    return pyotp.TOTP(secret).provisioning_uri(name=user.email, issuer_name="Omnix")


def verify_totp(secret: str, code: str) -> bool:
    """Validate a 6-digit TOTP code with a one-step tolerance window."""
    if not secret or not code:
        return False
    try:
        return pyotp.TOTP(secret).verify(str(code).strip().replace(" ", ""), valid_window=1)
    except Exception:
        return False


def make_two_factor_challenge(user: User) -> str:
    """Create a short-lived signed challenge used between password and 2FA steps."""
    return signing.TimestampSigner(salt="erp-2fa").sign(force_str(user.pk))


def resolve_two_factor_challenge(challenge: str, max_age: int = 300) -> User | None:
    """Return the user for a valid 2FA challenge."""
    try:
        value = signing.TimestampSigner(salt="erp-2fa").unsign(challenge or "", max_age=max_age)
        return User.objects.get(pk=value)
    except Exception:
        return None


def qr_for_totp(user: User, secret: str) -> str:
    """Return a QR code data URI for the TOTP provisioning URI."""
    return qr_code_data_uri(totp_uri(user, secret))


# ------------------------------------------------------------- register ----
@transaction.atomic
def register_user(*, email: str, password: str, first_name: str = "", last_name: str = "", company_name: str = "", request=None, verified: bool = False, plan=None, cycle: str = "monthly") -> User:
    """Register a new company, its Administrator user and the sign-up subscription."""
    from apps.company.models import Company
    from apps.company.services import provision_company

    ensure_roles()
    email = email.strip().lower()
    if User.objects.filter(email__iexact=email).exists():
        raise ValueError("An account with this email already exists.")
    company = Company.objects.create(
        name=(company_name or f"{first_name or email.split('@')[0]}'s Company").strip()[:150],
        email=email,
    )
    user = User.objects.create_user(
        email=email,
        password=password,
        first_name=first_name.strip()[:80],
        last_name=last_name.strip()[:80],
        company=company,
        role=Role.get_default("administrator"),
        email_verified=verified,
    )
    provision_company(company)
    from apps.billing.services import create_subscription

    create_subscription(company, plan=plan, cycle=cycle)
    if not verified:
        send_verification_email(request, user)
    return user


# ---------------------------------------------------------------- JWT ----
def issue_tokens_for_user(user: User, remember_me: bool = False) -> dict:
    """Issue a SimpleJWT refresh/access pair with custom claims."""
    from rest_framework_simplejwt.tokens import RefreshToken

    refresh = RefreshToken.for_user(user)
    if remember_me:
        refresh.set_exp(lifetime=timedelta(days=settings.SESSION_REMEMBER_DAYS))
    claims = {
        "email": user.email,
        "full_name": user.get_full_name(),
        "company_id": user.company_id,
        "role": user.role_slug or None,
        "is_superuser": user.is_superuser,
    }
    for key, value in claims.items():
        refresh[key] = value
        refresh.access_token[key] = value
    return {"refresh": str(refresh), "access": str(refresh.access_token)}


# ------------------------------------------------------------ sessions ----
def user_sessions(user: User, current_key: str | None = None) -> list[dict]:
    """List active database-backed sessions for a user."""
    try:
        from django.contrib.sessions.models import Session

        sessions = []
        for session in Session.objects.filter(expire_date__gt=timezone.now()).order_by("-expire_date"):
            data = session.get_decoded()
            if str(data.get("_auth_user_id")) != str(user.pk):
                continue
            ua = data.get("login_ua", "")
            sessions.append(
                {
                    "key": session.session_key,
                    "expire_date": session.expire_date,
                    "ip_address": data.get("login_ip", ""),
                    "user_agent": ua,
                    "device": ua.split(")")[0][:80] if ua else "Unknown device",
                    "is_current": current_key is not None and session.session_key == current_key,
                }
            )
        return sessions
    except Exception:  # pragma: no cover - non-database session engines
        return []


def revoke_session(user: User, session_key: str) -> bool:
    """Delete one of the user's sessions."""
    try:
        from django.contrib.sessions.models import Session

        session = Session.objects.filter(session_key=session_key).first()
        if session is None:
            return False
        if str(session.get_decoded().get("_auth_user_id")) != str(user.pk):
            return False
        session.delete()
        return True
    except Exception:  # pragma: no cover
        return False


def device_fingerprint(request) -> str:
    """Return a short hash of the request user agent (used in audit logs)."""
    return hashlib.sha256((request.META.get("HTTP_USER_AGENT", "") or "").encode()).hexdigest()[:16]


# ---------------------------------------------------------- Google OAuth ----
def google_configured() -> bool:
    """Return True when Google client credentials are set."""
    from django.conf import settings

    return bool(getattr(settings, "GOOGLE_CLIENT_ID", "") and getattr(settings, "GOOGLE_CLIENT_SECRET", ""))


def google_redirect_uri(request) -> str:
    """Build the OAuth callback URL for this request."""
    from django.urls import reverse

    return request.build_absolute_uri(reverse("accounts:google_callback"))


def google_authorization_url(request, state: str) -> str:
    """Build the Google OAuth consent URL."""
    from django.conf import settings

    params = {
        "client_id": settings.GOOGLE_CLIENT_ID,
        "redirect_uri": google_redirect_uri(request),
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "access_type": "online",
        "prompt": "select_account",
    }
    return "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode(params)


def google_exchange_code(request, code: str) -> dict:
    """Exchange an authorization code for tokens."""
    from django.conf import settings

    data = urllib.parse.urlencode(
        {
            "code": code,
            "client_id": settings.GOOGLE_CLIENT_ID,
            "client_secret": settings.GOOGLE_CLIENT_SECRET,
            "redirect_uri": google_redirect_uri(request),
            "grant_type": "authorization_code",
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        "https://oauth2.googleapis.com/token",
        data=data,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def google_fetch_userinfo(access_token: str) -> dict:
    """Fetch the signed-in user's profile from Google."""
    req = urllib.request.Request(
        "https://www.googleapis.com/oauth2/v3/userinfo",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))
