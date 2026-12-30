"""Email authentication backend (case-insensitive)."""

from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend


class EmailBackend(ModelBackend):
    """Authenticate users by email address and password."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        """Return the user when credentials are valid and the account is active."""
        UserModel = get_user_model()
        email = username or kwargs.get("email") or kwargs.get(UserModel.USERNAME_FIELD)
        if not email or password is None:
            return None
        email = str(email).strip().lower()
        try:
            user = UserModel.objects.get(email__iexact=email)
        except UserModel.DoesNotExist:
            # Run the hasher to reduce timing differences.
            UserModel().set_password(password)
            return None
        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None

    def get_user(self, user_id):
        """Load the session user with the relations every request reads."""
        UserModel = get_user_model()
        try:
            return UserModel._default_manager.select_related("role", "company", "branch").get(pk=user_id)
        except UserModel.DoesNotExist:
            return None
