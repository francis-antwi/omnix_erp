"""REST API for documents: versioning, bulk upload, access control and signed download URLs."""

from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.routers import DefaultRouter

from apps.core.api import TenantModelSerializer, TenantViewSet

from . import services
from .models import Document, DocumentCategory, DocumentVersion


class DocumentCategorySerializer(TenantModelSerializer):
    class Meta(TenantModelSerializer.Meta):
        model = DocumentCategory


class DocumentVersionSerializer(TenantModelSerializer):
    """Document version serializer."""

    uploaded_by_name = serializers.CharField(source="uploaded_by.get_full_name", read_only=True, default="")

    class Meta(TenantModelSerializer.Meta):
        model = DocumentVersion
        fields = ("id", "version", "file", "file_size", "checksum", "uploaded_by", "uploaded_by_name", "notes", "created_at")
        read_only_fields = fields


class DocumentSerializer(TenantModelSerializer):
    """Document serializer with version history and preview info."""

    versions = DocumentVersionSerializer(many=True, read_only=True)
    owner_name = serializers.CharField(source="owner.get_full_name", read_only=True, default="")
    category_name = serializers.CharField(source="category.name", read_only=True, default="")
    previewable = serializers.BooleanField(read_only=True)
    tag_list = serializers.ListField(read_only=True)

    class Meta(TenantModelSerializer.Meta):
        model = Document
        read_only_fields = ("company", "created_by", "created_at", "updated_at", "file_type", "file_size", "checksum", "version", "owner")


class DocumentViewSet(TenantViewSet):
    """Documents visible to the active user, with upload/version/bulk actions."""

    model = Document
    serializer_class = DocumentSerializer
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    filterset_fields = ["category", "file_type", "visibility"]
    search_fields = ["title", "description", "tags"]
    ordering_fields = ["created_at", "title", "version"]
    prefetch_related_fields = ("versions", "allowed_roles")
    action_permissions = {"new_version": "documents.update", "bulk_upload": "documents.create", "download": "documents.view"}

    def get_queryset(self):
        company = self.get_company()
        if company is None:
            return Document.all_objects.none()
        return services.accessible_documents(company, self.request.user)

    def get_object(self):
        """Check object-level access after lookup."""
        from django.shortcuts import get_object_or_404
        from rest_framework.exceptions import PermissionDenied

        obj = get_object_or_404(services.accessible_documents(self.get_company(), self.request.user), pk=self.kwargs["pk"]) if self.get_company() is not None else None
        if obj is None:
            from django.http import Http404

            raise Http404
        if not services.user_can_access(obj, self.request.user):
            raise PermissionDenied("You do not have access to this document.")
        self.check_object_permissions(self.request, obj)
        return obj

    def create(self, request, *args, **kwargs):
        company = self.get_company()
        if company is None:
            return Response({"detail": "No company in scope."}, status=400)
        upload = request.FILES.get("file")
        if upload is None:
            return Response({"file": ["This field is required."]}, status=400)
        category = None
        if request.data.get("category"):
            category = DocumentCategory.all_objects.filter(pk=request.data.get("category"), company=company).first()
        roles = None
        role_ids = request.data.getlist("allowed_roles") if hasattr(request.data, "getlist") else request.data.get("allowed_roles")
        if role_ids:
            from apps.accounts.models import Role

            ids = role_ids if isinstance(role_ids, (list, tuple)) else [role_ids]
            roles = Role.objects.filter(pk__in=ids)
        try:
            document = services.upload_document(
                company,
                title=request.data.get("title", ""),
                file=upload,
                category=category,
                user=request.user,
                description=request.data.get("description", ""),
                visibility=request.data.get("visibility", "company"),
                allowed_roles=roles,
                folder=request.data.get("folder", ""),
                tags=request.data.get("tags", ""),
            )
        except Exception as exc:
            return Response({"detail": str(exc)}, status=400)
        return Response(self.get_serializer(document).data, status=201)

    def perform_destroy(self, instance):
        if instance.owner_id != self.request.user.pk and not self.request.user.has_perm_code("documents.delete"):
            from rest_framework.exceptions import PermissionDenied

            raise PermissionDenied("Only the owner or a document manager can delete this document.")
        instance.delete()

    @action(detail=True, methods=["post"], url_path="new-version", parser_classes=[MultiPartParser, FormParser])
    def new_version(self, request, pk=None):
        """Upload a new version of the document."""
        document = self.get_object()
        upload = request.FILES.get("file")
        if upload is None:
            return Response({"file": ["This field is required."]}, status=400)
        try:
            version = services.create_new_version(document, upload, user=request.user, notes=request.data.get("notes", ""))
        except Exception as exc:
            return Response({"detail": str(exc)}, status=400)
        return Response(DocumentVersionSerializer(version, context=self.get_serializer_context()).data, status=201)

    @action(detail=False, methods=["post"], url_path="bulk-upload", parser_classes=[MultiPartParser, FormParser])
    def bulk_upload(self, request):
        """Upload several files at once; each file becomes its own document."""
        company = self.get_company()
        if company is None:
            return Response({"detail": "No company in scope."}, status=400)
        files = request.FILES.getlist("files")
        if not files:
            return Response({"files": ["Attach at least one file."]}, status=400)
        category = DocumentCategory.all_objects.filter(pk=request.data.get("category"), company=company).first() if request.data.get("category") else None
        created, errors = [], []
        for upload in files:
            try:
                created.append(
                    services.upload_document(
                        company,
                        title=request.data.get("title_prefix", "") + upload.name if request.data.get("title_prefix") else "",
                        file=upload,
                        category=category,
                        user=request.user,
                        visibility=request.data.get("visibility", "company"),
                        folder=request.data.get("folder", ""),
                        tags=request.data.get("tags", ""),
                    )
                )
            except Exception as exc:
                errors.append({"file": upload.name, "error": str(exc)})
        return Response({"created": self.get_serializer(created, many=True).data, "errors": errors}, status=201 if created else 400)

    @action(detail=True, methods=["get"])
    def download(self, request, pk=None):
        """Return the (signed when Cloudinary is active) download URL."""
        document = self.get_object()
        try:
            url = document.file.url
        except Exception as exc:
            return Response({"detail": f"File URL unavailable: {exc}"}, status=400)
        return Response({"id": document.pk, "title": document.title, "url": url, "file_type": document.file_type, "version": document.version})


class DocumentCategoryViewSet(TenantViewSet):
    """Document categories."""

    model = DocumentCategory
    serializer_class = DocumentCategorySerializer
    search_fields = ["name"]


router = DefaultRouter()
router.register("documents", DocumentViewSet, basename="documents")
router.register("documents/categories", DocumentCategoryViewSet, basename="documents-categories")
