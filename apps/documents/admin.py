"""Admin configuration for documents."""

from django.contrib import admin

from .models import Document, DocumentCategory, DocumentVersion


class DocumentVersionInline(admin.TabularInline):
    model = DocumentVersion
    extra = 0
    readonly_fields = ("version", "file", "file_size", "checksum", "uploaded_by", "notes")


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = ("title", "category", "file_type", "version", "visibility", "owner", "company")
    list_filter = ("visibility", "file_type", "category", "company")
    search_fields = ("title", "description", "tags")
    inlines = [DocumentVersionInline]


@admin.register(DocumentCategory)
class DocumentCategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "company")
    search_fields = ("name",)
