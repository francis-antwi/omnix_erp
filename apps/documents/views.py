"""Document web views: detail with versions/preview and bulk upload page."""

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import render

from apps.core.crud import ModuleDetailView
from apps.core.permissions import require_perm

from . import services
from .models import DocumentCategory


class DocumentDetailView(ModuleDetailView):
    """Document detail with preview, metadata and version history."""

    template_name = "documents/document_detail.html"

    def get_queryset(self):
        company = getattr(self.request, "company", None)
        if company is None:
            return self.module.model.objects.none()
        return services.accessible_documents(company, self.request.user)

    def get_object(self, queryset=None):
        document = super().get_object(queryset)
        if not services.user_can_access(document, self.request.user):
            raise PermissionDenied("You do not have access to this document.")
        return document

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["versions"] = self.object.versions.select_related("uploaded_by")
        try:
            context["file_url"] = self.object.file.url
        except Exception:
            context["file_url"] = ""
        return context


@login_required
@require_perm("documents.view")
def upload_page(request):
    """Drag-and-drop bulk upload page (posts to the bulk-upload API)."""
    categories = DocumentCategory.objects.all() if request.company else []
    return render(request, "documents/upload.html", {"categories": categories})
