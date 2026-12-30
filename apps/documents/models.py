"""Document management models with version history and role-based visibility."""

from django.conf import settings
from django.db import models

from apps.core.models import TenantModel
from apps.core.validators import validate_document_extension, validate_file_size


class DocumentCategory(TenantModel):
    """Document category / folder."""

    name = models.CharField(max_length=120)
    description = models.TextField(blank=True)

    class Meta(TenantModel.Meta):
        ordering = ["name"]
        verbose_name_plural = "document categories"

    def __str__(self):
        return self.name


class Document(TenantModel):
    """A versioned document stored in Cloudinary (or local media in development)."""

    VISIBILITY_CHOICES = [("company", "Everyone in company"), ("restricted", "Selected roles"), ("private", "Owner only")]

    title = models.CharField(max_length=200)
    category = models.ForeignKey(DocumentCategory, null=True, blank=True, on_delete=models.SET_NULL, related_name="documents")
    description = models.TextField(blank=True)
    file = models.FileField(upload_to="documents/", validators=[validate_file_size, validate_document_extension])
    file_type = models.CharField(max_length=20, blank=True, editable=False)
    file_size = models.PositiveBigIntegerField(default=0, editable=False)
    checksum = models.CharField(max_length=64, blank=True, editable=False)
    version = models.PositiveIntegerField(default=1, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="documents")
    visibility = models.CharField(max_length=20, choices=VISIBILITY_CHOICES, default="company")
    allowed_roles = models.ManyToManyField("accounts.Role", blank=True, related_name="shared_documents")
    folder = models.CharField(max_length=150, blank=True, help_text="Cloudinary folder (automatic if empty).")
    tags = models.CharField(max_length=250, blank=True, help_text="Comma separated tags.")

    class Meta(TenantModel.Meta):
        ordering = ["-created_at"]

    def __str__(self):
        return self.title

    @property
    def tag_list(self) -> list[str]:
        return [t.strip() for t in (self.tags or "").split(",") if t.strip()]

    @property
    def previewable(self) -> bool:
        return self.file_type in {"image", "pdf"}


class DocumentVersion(TenantModel):
    """Immutable snapshot of a document file at a version number."""

    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="versions")
    version = models.PositiveIntegerField()
    file = models.FileField(upload_to="documents/versions/")
    file_size = models.PositiveBigIntegerField(default=0)
    checksum = models.CharField(max_length=64, blank=True)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="document_versions")
    notes = models.CharField(max_length=250, blank=True)

    class Meta(TenantModel.Meta):
        ordering = ["-version"]
        constraints = [models.UniqueConstraint(fields=["company", "document", "version"], name="uniq_document_version")]

    def __str__(self):
        return f"{self.document.title} v{self.version}"
