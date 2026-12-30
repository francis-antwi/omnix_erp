"""Role, User, login attempt and device models."""

from django.conf import settings
from django.contrib.auth.models import AbstractBaseUser, PermissionsMixin
from django.core.validators import RegexValidator
from django.db import models
from django.utils import timezone
from django.utils import timezone as dj_timezone

from apps.core.fields import EncryptedTextField
from apps.core.models import TimeStampedModel
from apps.core.permissions import DEFAULT_ROLE_PERMISSIONS, ROLE_NAMES

from .managers import UserManager


class Role(TimeStampedModel):
    """Named role carrying a configurable list of permission codenames."""

    name = models.CharField(max_length=80, unique=True)
    slug = models.SlugField(max_length=80, unique=True)
    description = models.TextField(blank=True)
    permissions = models.JSONField(default=list, blank=True, help_text="List of codenames like sales.view or app.*")
    is_system = models.BooleanField(default=False)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    @classmethod
    def ensure_defaults(cls):
        """Create or refresh the built-in roles and their default permissions."""
        roles = {}
        for slug, name in ROLE_NAMES.items():
            role, created = cls.objects.get_or_create(
                slug=slug,
                defaults={
                    "name": name,
                    "permissions": list(DEFAULT_ROLE_PERMISSIONS.get(slug, [])),
                    "is_system": True,
                },
            )
            if not created and role.is_system and not role.permissions:
                role.permissions = list(DEFAULT_ROLE_PERMISSIONS.get(slug, []))
                role.save(update_fields=["permissions"])
            roles[slug] = role
        return roles

    @classmethod
    def get_default(cls, slug: str) -> "Role":
        """Return a built-in role, creating defaults on first use."""
        role = cls.objects.filter(slug=slug).first()
        if role is None:
            cls.ensure_defaults()
            role = cls.objects.get(slug=slug)
        return role


class User(AbstractBaseUser, PermissionsMixin):
    """Email-based user account. Belongs to one company (tenant)."""

    email = models.EmailField(unique=True)
    first_name = models.CharField(max_length=80)
    last_name = models.CharField(max_length=80, blank=True)
    phone = models.CharField(max_length=30, blank=True, validators=[RegexValidator(r"^\+?[0-9\s\-().]*$", "Enter a valid phone number.")])
    company = models.ForeignKey(
        "company.Company", null=True, blank=True, on_delete=models.SET_NULL, related_name="users"
    )
    branch = models.ForeignKey(
        "company.Branch", null=True, blank=True, on_delete=models.SET_NULL, related_name="members"
    )
    role = models.ForeignKey(Role, null=True, blank=True, on_delete=models.SET_NULL, related_name="users")
    avatar = models.ImageField(upload_to="avatars/", blank=True, null=True)
    theme = models.CharField(max_length=10, choices=[("light", "Light"), ("dark", "Dark")], default="light")
    timezone = models.CharField(max_length=64, default="UTC")
    email_verified = models.BooleanField(default=False)
    two_factor_enabled = models.BooleanField(default=False)
    totp_secret = EncryptedTextField(blank=True, default="")
    must_change_password = models.BooleanField(default=False)
    failed_login_count = models.PositiveIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    date_joined = models.DateTimeField(default=dj_timezone.now)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["first_name"]

    class Meta:
        ordering = ["first_name", "last_name", "email"]

    def __str__(self):
        return self.get_full_name() or self.email

    def get_full_name(self):
        """Return first and last name joined."""
        return f"{self.first_name} {self.last_name}".strip()

    def get_short_name(self):
        """Return the first name."""
        return self.first_name

    @property
    def initials(self):
        """Return up to two initials for avatars."""
        parts = [p for p in [self.first_name, self.last_name] if p]
        return "".join(p[0].upper() for p in parts)[:2] or (self.email[:1].upper() if self.email else "U")

    @property
    def is_locked(self) -> bool:
        """Return True while the account lockout is active."""
        return bool(self.locked_until and self.locked_until > timezone.now())

    @property
    def role_slug(self) -> str:
        return self.role.slug if self.role else ""

    def has_perm_code(self, codename: str) -> bool:
        """Check a role permission codename for this user."""
        from apps.core.permissions import user_has_perm

        return user_has_perm(self, codename)


class LoginAttempt(models.Model):
    """Audit record of every web and API login attempt."""

    email = models.CharField(max_length=254, db_index=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="login_attempts")
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=300, blank=True)
    success = models.BooleanField(default=False)
    reason = models.CharField(max_length=120, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        state = "success" if self.success else "failure"
        return f"{self.email} ({state}) at {self.created_at:%Y-%m-%d %H:%M}"


class UserDevice(models.Model):
    """A browser/device known for a user, used for device management."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="devices")
    device_id = models.CharField(max_length=64, unique=True)
    name = models.CharField(max_length=120, blank=True)
    user_agent = models.CharField(max_length=300, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    last_active = models.DateTimeField(default=timezone.now)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-last_active"]

    def __str__(self):
        return f"{self.name or self.device_id} ({self.user.email})"
