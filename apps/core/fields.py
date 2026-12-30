"""Custom encrypted model fields."""

from django.db import models

from .utils import decrypt_value, encrypt_value


class EncryptedTextField(models.TextField):
    """TextField that stores its value encrypted at rest with Fernet."""

    description = "Fernet-encrypted text"

    def get_prep_value(self, value):
        value = super().get_prep_value(value)
        if value in (None, ""):
            return value
        return encrypt_value(str(value))

    def from_db_value(self, value, expression, connection):
        return decrypt_value(value)

    def to_python(self, value):
        if value in (None, ""):
            return value
        return decrypt_value(str(value))
