"""Admin configuration for users, roles, login attempts and devices."""

from django import forms
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError

from .models import LoginAttempt, Role, User, UserDevice


class AdminUserCreationForm(forms.ModelForm):
    """Admin form for creating a user with a confirmed password."""

    password1 = forms.CharField(widget=forms.PasswordInput, label="Password")
    password2 = forms.CharField(widget=forms.PasswordInput, label="Password confirmation")

    class Meta:
        model = User
        fields = ("email", "first_name", "last_name", "company", "branch", "role", "is_staff", "is_active")

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("password1") != cleaned.get("password2"):
            self.add_error("password2", "Passwords do not match.")
        if cleaned.get("password1"):
            try:
                validate_password(cleaned["password1"])
            except ValidationError as exc:
                self.add_error("password1", exc)
        return cleaned

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data["password1"])
        if commit:
            user.save()
        return user


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    """Custom admin for the email-based user model."""

    add_form = AdminUserCreationForm
    ordering = ("email",)
    list_display = ("email", "first_name", "last_name", "company", "role", "is_active", "email_verified", "two_factor_enabled")
    list_filter = ("is_active", "is_staff", "role", "company", "email_verified")
    search_fields = ("email", "first_name", "last_name")
    readonly_fields = ("last_login", "date_joined", "failed_login_count", "locked_until")
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Personal info", {"fields": ("first_name", "last_name", "phone", "avatar", "theme", "timezone")}),
        ("Tenant", {"fields": ("company", "branch", "role")}),
        ("Security", {"fields": ("email_verified", "two_factor_enabled", "is_active", "is_staff", "is_superuser", "locked_until", "failed_login_count")}),
        ("Permissions", {"fields": ("groups", "user_permissions")}),
        ("Dates", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (None, {"classes": ("wide",), "fields": ("email", "first_name", "last_name", "company", "branch", "role", "password1", "password2", "is_staff", "is_active")}),
    )

    def get_form(self, request, obj=None, **kwargs):
        defaults = {"form": self.add_form} if obj is None else {}
        defaults.update(kwargs)
        return super().get_form(request, obj, **defaults)


@admin.register(Role)
class RoleAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "is_system", "permission_count")
    search_fields = ("name", "slug")
    list_filter = ("is_system",)

    @admin.display(description="Permissions")
    def permission_count(self, obj):
        return len(obj.permissions or [])


@admin.register(LoginAttempt)
class LoginAttemptAdmin(admin.ModelAdmin):
    list_display = ("email", "success", "reason", "ip_address", "created_at")
    list_filter = ("success",)
    search_fields = ("email", "ip_address")
    readonly_fields = ("email", "user", "ip_address", "user_agent", "success", "reason", "created_at")


@admin.register(UserDevice)
class UserDeviceAdmin(admin.ModelAdmin):
    list_display = ("user", "name", "ip_address", "is_active", "last_active")
    list_filter = ("is_active",)
    search_fields = ("user__email", "device_id", "name")
