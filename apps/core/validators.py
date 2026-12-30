"""Reusable model and form validators."""

import re

from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.utils.translation import gettext_lazy as _

phone_validator = RegexValidator(
    regex=r"^\+?[0-9][0-9\s\-().]{5,19}$",
    message=_("Enter a valid phone number (digits, spaces, +, -, parentheses)."),
)

ALLOWED_DOCUMENT_EXTENSIONS = {
    "pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "txt", "csv",
    "png", "jpg", "jpeg", "gif", "webp", "svg", "mp4", "webm", "mov", "zip",
}
ALLOWED_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp", "svg"}


class ComplexityPasswordValidator:
    """Require at least one letter and one digit (length is enforced by MinimumLengthValidator)."""

    def validate(self, password, user=None):
        if not re.search(r"[A-Za-z]", password or "") or not re.search(r"\d", password or ""):
            raise ValidationError(_("Password must contain at least one letter and one number."), code="password_not_complex")

    def get_help_text(self):
        return _("Your password must contain at least one letter and one number.")


def validate_file_size(file):
    """Reject uploads larger than MAX_UPLOAD_SIZE_MB."""
    from django.conf import settings

    limit = getattr(settings, "MAX_UPLOAD_SIZE_MB", 25) * 1024 * 1024
    if file.size > limit:
        raise ValidationError(_("File is too large. Maximum size is %(mb)s MB.") % {"mb": limit // (1024 * 1024)})


def validate_document_extension(file):
    """Allow only known document/media extensions."""
    ext = str(file.name).rsplit(".", 1)[-1].lower() if "." in str(file.name) else ""
    if ext not in ALLOWED_DOCUMENT_EXTENSIONS:
        raise ValidationError(_("Unsupported file type: .%(ext)s") % {"ext": ext or "unknown"})


def validate_image_extension(file):
    """Allow only image extensions."""
    ext = str(file.name).rsplit(".", 1)[-1].lower() if "." in str(file.name) else ""
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        raise ValidationError(_("Unsupported image type: .%(ext)s") % {"ext": ext or "unknown"})
