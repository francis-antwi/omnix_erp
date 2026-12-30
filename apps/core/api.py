"""Shared DRF base classes for tenant-scoped REST endpoints."""

from rest_framework import serializers, viewsets
from rest_framework.exceptions import PermissionDenied, ValidationError

from .exceptions import BusinessRuleError
from .permissions import RolePermission


def resolve_company(request):
    """Return the company in scope for an API request.

    Regular users are scoped to their own company. Superusers may select a
    company with the X-Company-ID header or the active_company_id session key.
    """
    user = getattr(request, "user", None)
    if not (user and user.is_authenticated):
        return None
    cached = getattr(request, "_erp_company", "unset")
    if cached != "unset":
        return cached
    company = None
    if user.is_superuser:
        company_id = request.headers.get("X-Company-ID") or request.session.get("active_company_id")
        if company_id:
            from apps.company.models import Company

            try:
                company = Company.objects.filter(pk=int(company_id)).first()
            except (TypeError, ValueError):
                company = None
    else:
        company = getattr(user, "company", None)
    request._erp_company = company
    return company


class TenantModelSerializer(serializers.ModelSerializer):
    """Base serializer: audit fields are read-only and set by the server."""

    class Meta:
        fields = "__all__"
        read_only_fields = ("company", "created_by", "created_at", "updated_at")


class TenantViewSet(viewsets.ModelViewSet):
    """Base viewset with company isolation, role permissions and tenant stamping."""

    model = None
    permission_classes = [RolePermission]
    select_related_fields: tuple[str, ...] = ()
    prefetch_related_fields: tuple[str, ...] = ()
    action_permissions: dict[str, str] = {}

    def get_company(self):
        return resolve_company(self.request)

    def get_queryset(self):
        model = self.model or self.queryset.model
        qs = model.all_objects.all() if hasattr(model, "all_objects") else model.objects.all()
        user = self.request.user
        company = self.get_company()
        if not user.is_superuser:
            if company is None:
                return qs.none()
            qs = qs.filter(company=company)
        elif company is not None:
            qs = qs.filter(company=company)
        if self.select_related_fields:
            qs = qs.select_related(*self.select_related_fields)
        if self.prefetch_related_fields:
            qs = qs.prefetch_related(*self.prefetch_related_fields)
        return qs

    def _tenant_fields(self):
        model = self.get_queryset().model
        return {f.name for f in model._meta.fields}

    def perform_create(self, serializer):
        fields = self._tenant_fields()
        company = self.get_company()
        user = self.request.user
        kwargs = {}
        if "company" in fields:
            if user.is_superuser and company is None:
                raise ValidationError({"detail": "Super admin must send the X-Company-ID header to select a company."})
            if company is None:
                raise ValidationError({"detail": "No company is assigned to your user."})
            kwargs["company"] = company
        if "created_by" in fields:
            kwargs["created_by"] = user
        try:
            instance = serializer.save(**kwargs)
        except BusinessRuleError as exc:
            raise ValidationError({"detail": str(exc)}) from exc
        self._audit("create", instance)

    def perform_update(self, serializer):
        instance = serializer.save()
        self._audit("update", instance)

    def perform_destroy(self, instance):
        self._audit("delete", instance)
        instance.delete()

    def _audit(self, action, instance):
        """Write an audit log row for a mutation made through the API."""
        try:
            from apps.audit.services import log_activity

            log_activity(
                self.request.user,
                getattr(instance, "company", None) or self.get_company(),
                action,
                request=getattr(self.request, "_request", None),
                object_repr=str(instance),
            )
        except Exception:  # pragma: no cover
            pass

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["company"] = self.get_company()
        return context


class ReadOnlyTenantViewSet(viewsets.ReadOnlyModelViewSet):
    """Read-only variant of TenantViewSet."""

    model = None
    permission_classes = [RolePermission]
    select_related_fields: tuple[str, ...] = ()
    prefetch_related_fields: tuple[str, ...] = ()
    action_permissions: dict[str, str] = {}

    def get_company(self):
        return resolve_company(self.request)

    def get_queryset(self):
        return TenantViewSet.get_queryset(self)

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["company"] = self.get_company()
        return context


def ensure_company(user):
    """Return the user's company or raise PermissionDenied."""
    company = getattr(user, "company", None)
    if company is None:
        raise PermissionDenied("No company is assigned to this account.")
    return company
