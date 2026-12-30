"""Web URLs and module registry for accounts."""

from django.urls import path

from apps.core.crud import crud_urlpatterns
from apps.core.registry import Module, register_modules
from apps.core.search import register_search

from .models import Role, User
from .views import (
    CustomPasswordResetCompleteView,
    CustomPasswordResetConfirmView,
    CustomPasswordResetDoneView,
    CustomPasswordResetView,
    DeviceRevokeView,
    GoogleCallbackView,
    GoogleLoginView,
    GooglePlanView,
    LoginView,
    LogoutView,
    PasswordChangeView,
    ProfileView,
    RegisterView,
    SecurityView,
    SessionRevokeView,
    TwoFactorLoginView,
    TwoFactorSetupView,
    save_team_member,
    verify_email,
)
from .forms import TeamMemberForm

app_name = "accounts"

MODULES = register_modules(
    [
        Module(
            app_label="accounts",
            slug="users",
            model=User,
            label="Team Member",
            icon="bi-people",
            form_class=TeamMemberForm,
            create_service=save_team_member,
            update_service=save_team_member,
            fields=["email", "first_name", "last_name", "phone", "role", "branch", "is_active"],
            columns=[("email", "Email"), ("get_full_name", "Name"), ("role", "Role"), ("branch", "Branch"), ("is_active", "Active")],
            search_fields=["email", "first_name", "last_name"],
            description="Users of the active company.",
        ),
        Module(
            app_label="accounts",
            slug="roles",
            model=Role,
            label="Role",
            icon="bi-shield-lock",
            fields=["name", "slug", "description", "permissions", "is_system"],
            columns=[("name", "Name"), ("slug", "Slug"), ("is_system", "System")],
            search_fields=["name", "slug"],
            description="Roles and permission lists.",
        ),
    ]
)

register_search(User, ["email", "first_name", "last_name"], "Team Members", "accounts_users_detail", "accounts")

urlpatterns = [
    path("register/", RegisterView.as_view(), name="register"),
    path("verify-email/<str:uidb64>/<str:token>/", verify_email, name="verify_email"),
    path("login/", LoginView.as_view(), name="login"),
    path("google/login/", GoogleLoginView.as_view(), name="google_login"),
    path("google/callback/", GoogleCallbackView.as_view(), name="google_callback"),
    path("google/plan/", GooglePlanView.as_view(), name="google_plan"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("2fa/verify/", TwoFactorLoginView.as_view(), name="two_factor_verify"),
    path("2fa/setup/", TwoFactorSetupView.as_view(), name="two_factor_setup"),
    path("profile/", ProfileView.as_view(), name="profile"),
    path("security/", SecurityView.as_view(), name="security"),
    path("security/devices/<int:pk>/revoke/", DeviceRevokeView.as_view(), name="device_revoke"),
    path("security/sessions/revoke/", SessionRevokeView.as_view(), name="session_revoke"),
    path("password-change/", PasswordChangeView.as_view(), name="password_change"),
    path("password-reset/", CustomPasswordResetView.as_view(), name="password_reset"),
    path("password-reset/done/", CustomPasswordResetDoneView.as_view(), name="password_reset_done"),
    path("password-reset/<str:uidb64>/<str:token>/", CustomPasswordResetConfirmView.as_view(), name="password_reset_confirm"),
    path("password-reset/complete/", CustomPasswordResetCompleteView.as_view(), name="password_reset_complete"),
] + crud_urlpatterns(MODULES)
