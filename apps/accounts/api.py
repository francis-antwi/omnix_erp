"""REST API for authentication, users, roles, devices and account security."""

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.mail import send_mail
from django.urls import path
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from rest_framework import generics, mixins, serializers, status, viewsets
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenRefreshView

from apps.core.api import resolve_company

from .models import LoginAttempt, Role, User, UserDevice
from .services import (
    authenticate_with_policy,
    bind_device_cookie,
    generate_totp_secret,
    issue_tokens_for_user,
    make_two_factor_challenge,
    qr_for_totp,
    register_device,
    register_user,
    resolve_two_factor_challenge,
    revoke_session,
    totp_uri,
    user_sessions,
    verify_email_token,
    verify_totp,
)


# ------------------------------------------------------------ serializers ----
class UserSerializer(serializers.ModelSerializer):
    """User representation for team management. Password is write-only."""

    role_name = serializers.CharField(source="role.name", read_only=True)
    company_name = serializers.CharField(source="company.name", read_only=True)
    password = serializers.CharField(write_only=True, required=False, allow_blank=False)

    class Meta:
        model = User
        fields = (
            "id", "email", "first_name", "last_name", "phone", "role", "role_name", "branch",
            "company", "company_name", "is_active", "email_verified", "two_factor_enabled",
            "theme", "timezone", "date_joined", "password",
        )
        read_only_fields = ("company", "email_verified", "two_factor_enabled", "date_joined")

    def validate_password(self, value):
        validate_password(value)
        return value

    def validate(self, attrs):
        company = self.context.get("company")
        branch = attrs.get("branch")
        if branch is not None and company is not None and branch.company_id != company.pk:
            raise serializers.ValidationError({"branch": "Branch does not belong to the active company."})
        if self.instance is None and not attrs.get("password"):
            raise serializers.ValidationError({"password": "Password is required when creating a user."})
        return attrs

    def create(self, validated_data):
        password = validated_data.pop("password")
        user = User(**validated_data)
        user.set_password(password)
        user.save()
        return user

    def update(self, instance, validated_data):
        password = validated_data.pop("password", None)
        instance = super().update(instance, validated_data)
        if password:
            instance.set_password(password)
            instance.save(update_fields=["password"])
        return instance


class ProfileSerializer(serializers.ModelSerializer):
    """Fields a user may read or update on their own profile."""

    role_name = serializers.CharField(source="role.name", read_only=True)
    company_name = serializers.CharField(source="company.name", read_only=True)

    class Meta:
        model = User
        fields = (
            "id", "email", "first_name", "last_name", "phone", "avatar", "theme", "timezone",
            "role", "role_name", "company", "company_name", "email_verified", "two_factor_enabled",
            "is_superuser", "date_joined",
        )
        read_only_fields = (
            "id", "email", "role", "role_name", "company", "company_name",
            "email_verified", "two_factor_enabled", "is_superuser", "date_joined",
        )


class RoleSerializer(serializers.ModelSerializer):
    """Role with configurable permissions."""

    user_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Role
        fields = ("id", "name", "slug", "description", "permissions", "is_system", "user_count", "created_at", "updated_at")
        read_only_fields = ("created_at", "updated_at")


class DeviceSerializer(serializers.ModelSerializer):
    """User device."""

    class Meta:
        model = UserDevice
        fields = ("id", "device_id", "name", "user_agent", "ip_address", "is_active", "last_active", "created_at")
        read_only_fields = fields


# ---------------------------------------------------------------- auth ----
class RegisterAPIView(APIView):
    """Register a company and its Administrator. Returns a JWT pair."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        email = (request.data.get("email") or "").strip().lower()
        password = request.data.get("password") or ""
        if not email or "@" not in email:
            return Response({"email": ["Enter a valid email address."]}, status=400)
        try:
            validate_password(password)
        except DjangoValidationError as exc:
            return Response({"password": list(exc.messages)}, status=400)
        if User.objects.filter(email__iexact=email).exists():
            return Response({"email": ["An account with this email already exists."]}, status=400)
        try:
            user = register_user(
                email=email,
                password=password,
                first_name=request.data.get("first_name", ""),
                last_name=request.data.get("last_name", ""),
                company_name=request.data.get("company_name", ""),
                plan=request.data.get("plan"),
                cycle=request.data.get("cycle") or "monthly",
                request=request,
            )
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=400)
        tokens = issue_tokens_for_user(user, remember_me=bool(request.data.get("remember_me")))
        return Response(
            {"user": ProfileSerializer(user).data, "detail": "Account created. Check your email for the verification link.", **tokens},
            status=status.HTTP_201_CREATED,
        )


class LoginAPIView(APIView):
    """JWT login with lockout, CAPTCHA and 2FA challenge support."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        result = authenticate_with_policy(
            request,
            email=request.data.get("email", ""),
            password=request.data.get("password", ""),
            captcha_token=request.data.get("captcha_token", ""),
            captcha_answer=request.data.get("captcha_answer", ""),
        )
        if result.locked:
            return Response({"detail": result.error, "locked": True}, status=status.HTTP_423_LOCKED)
        if not result.ok:
            payload = {"detail": result.error}
            if result.captcha:
                payload["captcha_required"] = True
                payload["captcha"] = result.captcha
            return Response(payload, status=status.HTTP_401_UNAUTHORIZED)
        if result.two_factor_required:
            return Response(
                {"two_factor_required": True, "challenge": make_two_factor_challenge(result.user)},
                status=status.HTTP_202_ACCEPTED,
            )
        user = result.user
        tokens = issue_tokens_for_user(user, remember_me=bool(request.data.get("remember_me")))
        device = register_device(request, user)
        response = Response({"user": ProfileSerializer(user).data, **tokens})
        return bind_device_cookie(response, device)


class TwoFactorLoginAPIView(APIView):
    """Exchange a 2FA challenge and TOTP code for a JWT pair."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        user = resolve_two_factor_challenge(request.data.get("challenge", ""))
        if user is None or not user.is_active:
            return Response({"detail": "The challenge is invalid or expired."}, status=400)
        if not verify_totp(user.totp_secret, request.data.get("code", "")):
            return Response({"code": ["Invalid authenticator code."]}, status=400)
        tokens = issue_tokens_for_user(user, remember_me=bool(request.data.get("remember_me")))
        return Response({"user": ProfileSerializer(user).data, **tokens})


class LogoutAPIView(APIView):
    """Blacklist a refresh token."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        refresh = request.data.get("refresh")
        if not refresh:
            return Response({"refresh": ["This field is required."]}, status=400)
        try:
            RefreshToken(refresh).blacklist()
        except TokenError:
            return Response({"detail": "Token is invalid or already blacklisted."}, status=400)
        return Response({"detail": "Signed out."})


class MeAPIView(generics.RetrieveUpdateAPIView):
    """Current user profile."""

    serializer_class = ProfileSerializer
    http_method_names = ["get", "patch", "put", "head", "options"]

    def get_object(self):
        return self.request.user


class PasswordChangeAPIView(APIView):
    """Change the password of the signed-in user."""

    def post(self, request):
        user = request.user
        old = request.data.get("old_password", "")
        new = request.data.get("new_password", "")
        if not user.check_password(old):
            return Response({"old_password": ["Current password is incorrect."]}, status=400)
        try:
            validate_password(new, user=user)
        except DjangoValidationError as exc:
            return Response({"new_password": list(exc.messages)}, status=400)
        user.set_password(new)
        user.save(update_fields=["password"])
        return Response({"detail": "Password changed."})


class PasswordResetRequestAPIView(APIView):
    """Send a password reset email."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        email = (request.data.get("email") or "").strip().lower()
        user = User.objects.filter(email__iexact=email, is_active=True).first()
        if user is not None:
            uid = urlsafe_base64_encode(force_bytes(user.pk))
            token = default_token_generator.make_token(user)
            link = f"{settings.SITE_URL}/accounts/password-reset/{uid}/{token}/"
            send_mail(
                "Reset your ERP password",
                f"Hello {user.first_name or user.email},\n\nUse this link to choose a new password:\n{link}\n\nIf you did not ask for this, ignore this email.",
                settings.DEFAULT_FROM_EMAIL,
                [user.email],
                fail_silently=True,
            )
        return Response({"detail": "If the account exists, a reset email has been sent."})


class PasswordResetConfirmAPIView(APIView):
    """Confirm a password reset with uid, token and new_password."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        uidb64 = request.data.get("uid", "")
        token = request.data.get("token", "")
        new_password = request.data.get("new_password", "")
        try:
            user = User.objects.get(pk=force_str(urlsafe_base64_decode(uidb64)))
        except (User.DoesNotExist, ValueError, TypeError, OverflowError):
            return Response({"detail": "Invalid reset link."}, status=400)
        if not default_token_generator.check_token(user, token):
            return Response({"detail": "Invalid or expired reset token."}, status=400)
        try:
            validate_password(new_password, user=user)
        except DjangoValidationError as exc:
            return Response({"new_password": list(exc.messages)}, status=400)
        user.set_password(new_password)
        user.failed_login_count = 0
        user.locked_until = None
        user.save(update_fields=["password", "failed_login_count", "locked_until"])
        return Response({"detail": "Password has been reset."})


class EmailVerifyAPIView(APIView):
    """Verify an email address with uid and token."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        user = verify_email_token(request.data.get("uid", ""), request.data.get("token", ""))
        if user is None:
            return Response({"detail": "Invalid or expired verification link."}, status=400)
        return Response({"detail": "Email verified.", "email": user.email})


class TwoFactorSetupAPIView(APIView):
    """Return the TOTP provisioning URI and QR code for the current user."""

    def get(self, request):
        user = request.user
        if not user.totp_secret:
            user.totp_secret = generate_totp_secret()
            user.save(update_fields=["totp_secret"])
        return Response(
            {
                "enabled": user.two_factor_enabled,
                "secret": user.totp_secret,
                "otp_uri": totp_uri(user, user.totp_secret),
                "qr_code": qr_for_totp(user, user.totp_secret),
            }
        )

    def post(self, request):
        """Enable 2FA by confirming a valid code."""
        user = request.user
        if not verify_totp(user.totp_secret, request.data.get("code", "")):
            return Response({"code": ["Invalid authenticator code."]}, status=400)
        user.two_factor_enabled = True
        user.save(update_fields=["two_factor_enabled"])
        return Response({"detail": "Two-factor authentication enabled.", "enabled": True})

    def delete(self, request):
        """Disable 2FA after confirming the password."""
        user = request.user
        if not user.check_password(request.data.get("password", "")):
            return Response({"password": ["Current password is incorrect."]}, status=400)
        user.two_factor_enabled = False
        user.save(update_fields=["two_factor_enabled"])
        return Response({"detail": "Two-factor authentication disabled.", "enabled": False})


# ------------------------------------------------------------ viewsets ----
class UserViewSet(viewsets.ModelViewSet):
    """Team members of the active company."""

    serializer_class = UserSerializer
    required_permission = "accounts.view"
    action_permissions = {
        "create": "accounts.create",
        "update": "accounts.update",
        "partial_update": "accounts.update",
        "destroy": "accounts.delete",
    }
    search_fields = ["email", "first_name", "last_name", "phone"]
    ordering_fields = ["email", "first_name", "date_joined"]
    filterset_fields = ["is_active", "role", "branch"]

    def get_queryset(self):
        user = self.request.user
        company = resolve_company(self.request)
        qs = User.objects.select_related("company", "role", "branch")
        if user.is_superuser and company is None:
            return qs
        if company is None:
            return qs.none()
        return qs.filter(company=company)

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["company"] = resolve_company(self.request)
        return context

    def perform_create(self, serializer):
        company = resolve_company(self.request)
        if company is None:
            raise serializers.ValidationError({"detail": "Select a company first."})
        data = serializer.validated_data
        if data.get("is_active", True) and not data.get("is_superuser", False):
            from apps.billing.services import ensure_seat_available
            from apps.core.exceptions import BusinessRuleError

            try:
                ensure_seat_available(company)
            except BusinessRuleError as exc:
                raise serializers.ValidationError({"detail": str(exc)})
        serializer.save(company=company, email_verified=True)

    def perform_update(self, serializer):
        instance = serializer.instance
        data = serializer.validated_data
        company = data.get("company") or instance.company
        will_active = data.get("is_active", instance.is_active)
        will_superuser = data.get("is_superuser", instance.is_superuser)
        takes_seat = (
            will_active and not will_superuser and company is not None
            and not (instance.is_active and not instance.is_superuser and instance.company_id == company.pk)
        )
        if takes_seat:
            from apps.billing.services import ensure_seat_available
            from apps.core.exceptions import BusinessRuleError

            exclude = instance if instance.company_id == company.pk else None
            try:
                ensure_seat_available(company, exclude_user=exclude)
            except BusinessRuleError as exc:
                raise serializers.ValidationError({"detail": str(exc)})
        serializer.save()

    def perform_destroy(self, instance):
        if instance.pk == self.request.user.pk:
            raise serializers.ValidationError({"detail": "You cannot delete your own account."})
        instance.is_active = False
        instance.save(update_fields=["is_active"])


class RoleViewSet(viewsets.ModelViewSet):
    """Roles with configurable permissions."""

    queryset = Role.objects.all()
    serializer_class = RoleSerializer
    required_permission = "accounts.view"
    action_permissions = {
        "create": "accounts.create",
        "update": "accounts.update",
        "partial_update": "accounts.update",
        "destroy": "accounts.delete",
    }
    search_fields = ["name", "slug", "description"]
    ordering_fields = ["name", "created_at"]
    filterset_fields = ["is_system"]

    def get_queryset(self):
        from django.db.models import Count

        return Role.objects.annotate(user_count=Count("users"))


class DeviceViewSet(mixins.ListModelMixin, mixins.DestroyModelMixin, viewsets.GenericViewSet):
    """Devices registered to the signed-in user. DELETE revokes the device."""

    serializer_class = DeviceSerializer
    permission_classes = [IsAuthenticated]
    required_permission = "accounts.view"

    def get_queryset(self):
        return UserDevice.objects.filter(user=self.request.user)

    def perform_destroy(self, instance):
        instance.is_active = False
        instance.save(update_fields=["is_active"])


class LoginHistoryAPIView(APIView):
    """Login history for the signed-in user."""

    def get(self, request):
        attempts = LoginAttempt.objects.filter(email__iexact=request.user.email)[:50]
        return Response(
            [
                {
                    "id": a.pk,
                    "success": a.success,
                    "reason": a.reason,
                    "ip_address": a.ip_address,
                    "user_agent": a.user_agent,
                    "created_at": a.created_at,
                }
                for a in attempts
            ]
        )


class SessionAPIView(APIView):
    """List and revoke database sessions for the signed-in user."""

    def get(self, request):
        return Response(user_sessions(request.user, request.session.session_key))

    def delete(self, request):
        key = request.data.get("session_key", "")
        if key == request.session.session_key:
            return Response({"detail": "Use logout to end the current session."}, status=400)
        if not revoke_session(request.user, key):
            return Response({"detail": "Session not found."}, status=404)
        return Response({"detail": "Session revoked."})


urlpatterns = [
    path("auth/register/", RegisterAPIView.as_view(), name="api_register"),
    path("auth/login/", LoginAPIView.as_view(), name="api_login"),
    path("auth/token/", LoginAPIView.as_view(), name="api_token"),
    path("auth/token/refresh/", TokenRefreshView.as_view(), name="api_token_refresh"),
    path("auth/logout/", LogoutAPIView.as_view(), name="api_logout"),
    path("auth/2fa/login/", TwoFactorLoginAPIView.as_view(), name="api_2fa_login"),
    path("auth/2fa/setup/", TwoFactorSetupAPIView.as_view(), name="api_2fa_setup"),
    path("auth/me/", MeAPIView.as_view(), name="api_me"),
    path("auth/password/change/", PasswordChangeAPIView.as_view(), name="api_password_change"),
    path("auth/password/reset/", PasswordResetRequestAPIView.as_view(), name="api_password_reset"),
    path("auth/password/reset/confirm/", PasswordResetConfirmAPIView.as_view(), name="api_password_reset_confirm"),
    path("auth/email/verify/", EmailVerifyAPIView.as_view(), name="api_email_verify"),
    path("auth/login-history/", LoginHistoryAPIView.as_view(), name="api_login_history"),
    path("auth/sessions/", SessionAPIView.as_view(), name="api_sessions"),
]

from rest_framework.routers import DefaultRouter  # noqa: E402

router = DefaultRouter()
router.register("accounts/users", UserViewSet, basename="accounts-users")
router.register("accounts/roles", RoleViewSet, basename="accounts-roles")
router.register("accounts/devices", DeviceViewSet, basename="accounts-devices")
