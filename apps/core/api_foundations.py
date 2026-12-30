"""REST API for Phase 1 shared foundations: approval workflows and document numbering rules."""

from django.db.models import Q
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.routers import DefaultRouter

from apps.company.models import Branch

from . import approval_service
from .api import ReadOnlyTenantViewSet, TenantModelSerializer, TenantViewSet, resolve_company
from .exceptions import BusinessRuleError
from .models import ApprovalAction, ApprovalRequest, ApprovalRule, DocumentNumberingRule
from .permissions import user_has_perm

ADMIN_ROLES = {"super-admin", "administrator"}


def _is_admin(user):
    if not user or not user.is_authenticated:
        return False
    if user.is_superuser or user.is_staff:
        return True
    role = getattr(user, "role", None)
    return role is not None and getattr(role, "slug", None) in ADMIN_ROLES


def _validate_branch_company(serializer, branch, company):
    """Reject branches that belong to another company."""
    if branch is not None and company is not None and branch.company_id != company.pk:
        raise ValidationError({"branch": "Branch must belong to your company."})
    return branch


class BranchScopedConfigSerializer(TenantModelSerializer):
    """Base serializer that validates branch ownership from the request context."""

    def validate_branch(self, branch):
        company = self.context.get("company")
        if company is None and self.instance is not None:
            company = self.instance.company
        return _validate_branch_company(self, branch, company)


class DocumentNumberingRuleSerializer(BranchScopedConfigSerializer):
    class Meta(TenantModelSerializer.Meta):
        model = DocumentNumberingRule
        fields = (
            "id",
            "branch",
            "document_type",
            "name",
            "prefix",
            "suffix",
            "padding",
            "next_number",
            "reset_period",
            "last_reset_key",
            "is_active",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "last_reset_key", "created_at", "updated_at")

    def validate_padding(self, value):
        if value < 1 or value > 12:
            raise ValidationError("Padding must be between 1 and 12.")
        return value


class ApprovalRuleSerializer(BranchScopedConfigSerializer):
    class Meta(TenantModelSerializer.Meta):
        model = ApprovalRule
        fields = (
            "id",
            "branch",
            "document_type",
            "name",
            "min_amount",
            "max_amount",
            "requires_approval",
            "approver_role",
            "approver_permission",
            "self_approval_allowed",
            "is_active",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")

    def validate(self, attrs):
        attrs = super().validate(attrs)
        min_amount = attrs.get("min_amount", getattr(self.instance, "min_amount", None))
        max_amount = attrs.get("max_amount", getattr(self.instance, "max_amount", None))
        if min_amount is not None and max_amount is not None and min_amount > max_amount:
            raise ValidationError({"max_amount": "Maximum amount must be greater than or equal to minimum amount."})
        role = attrs.get("approver_role", getattr(self.instance, "approver_role", None))
        company = self.context.get("company") or (self.instance.company if self.instance is not None else None)
        if role is not None and company is not None and getattr(role, "company_id", None) not in (company.pk, None):
            raise ValidationError({"approver_role": "Role must belong to your company."})
        return attrs


class ApprovalActionSerializer(TenantModelSerializer):
    actor_name = serializers.SerializerMethodField()

    class Meta(TenantModelSerializer.Meta):
        model = ApprovalAction
        fields = ("id", "action", "actor", "actor_name", "comment", "created_at")
        read_only_fields = fields

    def get_actor_name(self, obj):
        if obj.actor is None:
            return ""
        return obj.actor.get_full_name() or obj.actor.email


class ApprovalRequestSerializer(TenantModelSerializer):
    requested_by_name = serializers.SerializerMethodField()
    decided_by_name = serializers.SerializerMethodField()
    actions = ApprovalActionSerializer(many=True, read_only=True)

    class Meta(TenantModelSerializer.Meta):
        model = ApprovalRequest
        fields = (
            "id",
            "branch",
            "document_type",
            "document_id",
            "amount",
            "status",
            "requested_by",
            "requested_by_name",
            "requested_at",
            "decided_by",
            "decided_by_name",
            "decided_at",
            "reason",
            "metadata",
            "idempotency_key",
            "actions",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields

    def get_requested_by_name(self, obj):
        if obj.requested_by is None:
            return ""
        return obj.requested_by.get_full_name() or obj.requested_by.email

    def get_decided_by_name(self, obj):
        if obj.decided_by is None:
            return ""
        return obj.decided_by.get_full_name() or obj.decided_by.email


class DocumentNumberingRuleViewSet(TenantViewSet):
    """CRUD for configurable document numbering rules (company administrators)."""

    model = DocumentNumberingRule
    serializer_class = DocumentNumberingRuleSerializer
    action_permissions = {
        "list": "siteconfig.view",
        "retrieve": "siteconfig.view",
        "create": "siteconfig.update",
        "update": "siteconfig.update",
        "partial_update": "siteconfig.update",
        "destroy": "siteconfig.update",
    }
    filterset_fields = ["document_type", "branch", "is_active", "reset_period"]
    search_fields = ["document_type", "name", "prefix"]
    ordering_fields = ["document_type", "next_number", "created_at"]
    select_related_fields = ("branch",)

    def perform_create(self, serializer):
        super().perform_create(serializer)

    def perform_update(self, serializer):
        company = serializer.instance.company
        branch = serializer.validated_data.get("branch", serializer.instance.branch)
        _validate_branch_company(serializer, branch, company)
        super().perform_update(serializer)


class ApprovalRuleViewSet(TenantViewSet):
    """CRUD for configurable approval rules (company administrators)."""

    model = ApprovalRule
    serializer_class = ApprovalRuleSerializer
    action_permissions = {
        "list": "siteconfig.view",
        "retrieve": "siteconfig.view",
        "create": "siteconfig.update",
        "update": "siteconfig.update",
        "partial_update": "siteconfig.update",
        "destroy": "siteconfig.update",
    }
    filterset_fields = ["document_type", "branch", "is_active", "requires_approval"]
    search_fields = ["document_type", "name", "approver_permission"]
    ordering_fields = ["document_type", "min_amount", "created_at"]
    select_related_fields = ("branch", "approver_role")

    def perform_update(self, serializer):
        company = serializer.instance.company
        branch = serializer.validated_data.get("branch", serializer.instance.branch)
        _validate_branch_company(serializer, branch, company)
        super().perform_update(serializer)


class ApprovalRequestViewSet(ReadOnlyTenantViewSet):
    """Approval inbox: list/retrieve requests, approve, reject or cancel them."""

    model = ApprovalRequest
    serializer_class = ApprovalRequestSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["status", "document_type", "branch", "requested_by"]
    search_fields = ["document_type", "document_id", "reason"]
    ordering_fields = ["requested_at", "amount", "status"]
    select_related_fields = ("branch", "requested_by", "decided_by")
    prefetch_related_fields = ("actions", "actions__actor")

    def get_company(self):
        return resolve_company(self.request)

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if _is_admin(user):
            return qs
        company = resolve_company(self.request)
        if company is None:
            return qs.none()
        allowed_types = []
        rules = ApprovalRule.all_objects.filter(company=company, is_active=True)
        for rule in rules:
            if rule.approver_permission and not user_has_perm(user, rule.approver_permission):
                continue
            if rule.approver_role_id and getattr(user, "role_id", None) != rule.approver_role_id:
                if not (user.is_superuser or user.is_staff):
                    continue
            allowed_types.append(rule.document_type)
        return qs.filter(
            Q(requested_by=user)
            | Q(decided_by=user)
            | Q(status="pending", document_type__in=allowed_types)
        ).distinct()

    def _run_action(self, request, service_func, require_owner=False):
        obj = self.get_object()
        user = request.user
        if require_owner and not _is_admin(user) and obj.requested_by_id != user.pk:
            raise PermissionDenied("Only the requester or an administrator can cancel this request.")
        try:
            updated = service_func(obj, user, comment=request.data.get("comment", "") or request.data.get("reason", ""))
        except BusinessRuleError as exc:
            raise ValidationError({"detail": str(exc)}) from exc
        fresh = self.get_queryset().get(pk=updated.pk)
        return Response(self.get_serializer(fresh).data)

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        return self._run_action(request, approval_service.approve_request)

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        return self._run_action(request, approval_service.reject_request)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        return self._run_action(request, approval_service.cancel_request, require_owner=True)


router = DefaultRouter()
router.register("document-numbering-rules", DocumentNumberingRuleViewSet, basename="document-numbering-rule")
router.register("approvals/rules", ApprovalRuleViewSet, basename="approval-rule")
router.register("approvals/requests", ApprovalRequestViewSet, basename="approval-request")
