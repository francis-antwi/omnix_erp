"""REST API for companies, branches and fiscal years."""

from rest_framework import serializers, viewsets
from rest_framework.exceptions import PermissionDenied

from apps.core.api import TenantModelSerializer, TenantViewSet
from apps.core.permissions import RolePermission

from .models import Branch, Company, FiscalYear


class CompanySerializer(serializers.ModelSerializer):
    """Company serializer."""

    class Meta:
        model = Company
        fields = "__all__"
        read_only_fields = ("slug", "created_at", "updated_at")


class BranchSerializer(TenantModelSerializer):
    """Branch serializer."""

    class Meta(TenantModelSerializer.Meta):
        model = Branch


class FiscalYearSerializer(TenantModelSerializer):
    """Fiscal year serializer."""

    class Meta(TenantModelSerializer.Meta):
        model = FiscalYear


class CompanyViewSet(viewsets.ModelViewSet):
    """Companies: regular users only see their own company; superusers manage all."""

    queryset = Company.objects.all()
    serializer_class = CompanySerializer
    permission_classes = [RolePermission]
    required_permission = "company.view"
    search_fields = ["name", "email", "tax_id"]
    ordering_fields = ["name", "created_at"]
    filterset_fields = ["is_active", "country", "currency"]

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return Company.objects.all()
        return Company.objects.filter(pk=getattr(user, "company_id", None) or 0)

    def perform_create(self, serializer):
        if not self.request.user.is_superuser:
            raise PermissionDenied("Only super admins can create companies.")
        company = serializer.save()
        from .services import provision_company

        provision_company(company)

    def perform_destroy(self, instance):
        if not self.request.user.is_superuser:
            raise PermissionDenied("Only super admins can delete companies.")
        instance.delete()


class BranchViewSet(TenantViewSet):
    """Company branches."""

    model = Branch
    serializer_class = BranchSerializer
    filterset_fields = ["is_active", "is_head_office", "city"]
    search_fields = ["name", "code", "city"]
    ordering_fields = ["name", "code", "created_at"]


class FiscalYearViewSet(TenantViewSet):
    """Fiscal years."""

    model = FiscalYear
    serializer_class = FiscalYearSerializer
    filterset_fields = ["is_closed"]
    search_fields = ["name"]
    ordering_fields = ["start_date", "end_date"]
