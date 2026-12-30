"""Web URLs and module registry for documents."""

from django.urls import path

from apps.core.crud import crud_urlpatterns
from apps.core.registry import Module, register_modules

from .models import Document, DocumentCategory
from .views import DocumentDetailView, upload_page

app_name = "documents"

MODULES = register_modules(
    [
        Module(app_label="documents", slug="documents", model=Document, label="Document", icon="bi-folder2-open", detail_view=DocumentDetailView, columns=[("title", "Title"), ("category", "Category"), ("file_type", "Type"), ("version", "Version"), ("owner", "Owner"), ("created_at", "Uploaded")], search_fields=["title", "description", "tags"], description="Versioned company documents."),
        Module(app_label="documents", slug="categories", model=DocumentCategory, label="Document Category", icon="bi-folder", search_fields=["name"]),
    ]
)

urlpatterns = crud_urlpatterns(MODULES) + [
    path("upload/", upload_page, name="upload_page"),
]
