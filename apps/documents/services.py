"""Document services: upload with checksum, versioning, access control and search."""

import hashlib
import os

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q

from apps.core.exceptions import BusinessRuleError
from apps.core.permissions import user_has_perm
from apps.core.validators import validate_document_extension, validate_file_size

from .models import Document, DocumentVersion

IMAGE_TYPES = {"png", "jpg", "jpeg", "gif", "webp", "svg"}
VIDEO_TYPES = {"mp4", "webm", "mov"}


def file_checksum(file) -> str:
    """Compute a SHA-256 checksum of an uploaded file without consuming it."""
    digest = hashlib.sha256()
    try:
        file.seek(0)
    except (AttributeError, ValueError):
        pass
    for chunk in file.chunks():
        digest.update(chunk)
    try:
        file.seek(0)
    except (AttributeError, ValueError):
        pass
    return digest.hexdigest()


def detect_file_type(name: str) -> str:
    """Classify a file by extension for preview handling."""
    ext = str(name).rsplit(".", 1)[-1].lower() if "." in str(name) else ""
    if ext in IMAGE_TYPES:
        return "image"
    if ext in VIDEO_TYPES:
        return "video"
    if ext == "pdf":
        return "pdf"
    if ext in {"xls", "xlsx", "csv"}:
        return "spreadsheet"
    if ext in {"doc", "docx", "txt", "ppt", "pptx"}:
        return "document"
    return "other"


def _validate(file):
    try:
        validate_file_size(file)
        validate_document_extension(file)
    except ValidationError as exc:
        raise BusinessRuleError("; ".join(exc.messages)) from exc


@transaction.atomic
def upload_document(company, title: str, file, category=None, user=None, description: str = "", visibility: str = "company", allowed_roles=None, folder: str = "", tags: str = "") -> Document:
    """Store a new document (version 1, checksum, automatic folder) and its initial version row."""
    if file is None:
        raise BusinessRuleError("A file is required.")
    if not (title or "").strip():
        title = os.path.basename(getattr(file, "name", "Document"))
    _validate(file)
    size = file.size
    checksum = file_checksum(file)
    creator = user if (user is not None and getattr(user, "is_authenticated", False)) else None
    document = Document.all_objects.create(
        company=company,
        title=title.strip()[:200],
        category=category,
        description=description,
        file=file,
        file_type=detect_file_type(file.name),
        file_size=size,
        checksum=checksum,
        version=1,
        owner=creator,
        visibility=visibility,
        folder=(folder or "").strip()[:150],
        tags=tags,
        created_by=creator,
    )
    if allowed_roles:
        document.allowed_roles.set(allowed_roles.filter(company=company) if hasattr(allowed_roles, "filter") else allowed_roles)
    DocumentVersion.all_objects.create(
        company=company,
        document=document,
        version=1,
        file=document.file.name,
        file_size=size,
        checksum=checksum,
        uploaded_by=creator,
        notes="Initial version",
        created_by=creator,
    )
    return document


@transaction.atomic
def create_new_version(document: Document, file, user=None, notes: str = "") -> DocumentVersion:
    """Replace the current document file and record a new immutable version."""
    if file is None:
        raise BusinessRuleError("A file is required.")
    _validate(file)
    size = file.size
    checksum = file_checksum(file)
    new_version = document.version + 1
    document.file = file
    document.file_size = size
    document.checksum = checksum
    document.version = new_version
    document.save(update_fields=["file", "file_size", "checksum", "version", "updated_at"])
    creator = user if (user is not None and getattr(user, "is_authenticated", False)) else None
    return DocumentVersion.all_objects.create(
        company=document.company,
        document=document,
        version=new_version,
        file=document.file.name,
        file_size=size,
        checksum=checksum,
        uploaded_by=creator,
        notes=notes[:250],
        created_by=creator,
    )


def user_can_access(document: Document, user) -> bool:
    """Return True when the user may read the document."""
    if not (user and user.is_authenticated):
        return False
    if user.is_superuser or user.is_staff:
        return True
    if user.company_id != document.company_id:
        return False
    if document.owner_id == user.pk:
        return True
    role = getattr(user, "role", None)
    if role is not None and role.slug in {"super-admin", "administrator"}:
        return True
    if not user_has_perm(user, "documents.view"):
        return False
    if document.visibility == "company":
        return True
    if document.visibility == "restricted" and role is not None:
        return document.allowed_roles.filter(pk=role.pk).exists()
    return False


def accessible_documents(company, user):
    """Return the queryset of documents the user may access."""
    qs = Document.all_objects.filter(company=company).select_related("category", "owner").prefetch_related("allowed_roles")
    if user.is_superuser or user.is_staff:
        return qs
    role = getattr(user, "role", None)
    if role is not None and role.slug in {"super-admin", "administrator"}:
        return qs
    condition = Q(owner=user) | Q(visibility="company")
    if role is not None:
        condition |= Q(visibility="restricted", allowed_roles=role)
    return qs.filter(condition).distinct()


def search_documents(company, user, query: str = "", category=None):
    """Full-text-ish search over title, description and tags within accessible documents."""
    qs = accessible_documents(company, user)
    query = (query or "").strip()
    if query:
        qs = qs.filter(Q(title__icontains=query) | Q(description__icontains=query) | Q(tags__icontains=query))
    if category:
        qs = qs.filter(category=category)
    return qs


# Shared document engine (configurable numbering and document status transitions).
from apps.core.document_service import (  # noqa: E402,F401
    configure_numbering,
    generate_document_number,
    get_numbering_rule,
    transition_status,
)
