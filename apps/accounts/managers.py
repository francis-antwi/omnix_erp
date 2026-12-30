"""User manager for the email-based custom user model."""

from django.contrib.auth.base_user import BaseUserManager


class UserManager(BaseUserManager):
    """Manager that creates users keyed by email."""

    use_in_migrations = True

    def _create_user(self, email, password, **extra_fields):
        if not email:
            raise ValueError("The email address is required.")
        email = self.normalize_email(email).lower()
        user = self.model(email=email, **extra_fields)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra_fields):
        """Create a regular user."""
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email, password=None, **extra_fields):
        """Create a platform superuser attached to the Super Admin role."""
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("email_verified", True)
        if not extra_fields.get("role"):
            from .models import Role

            super_admin, _ = Role.objects.get_or_create(
                slug="super-admin",
                defaults={"name": "Super Admin", "permissions": ["*"], "is_system": True},
            )
            extra_fields["role"] = super_admin
        return self._create_user(email, password, **extra_fields)

    def active(self):
        """Return the queryset of active users."""
        return self.get_queryset().filter(is_active=True)
