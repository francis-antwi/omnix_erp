"""REST API for finance."""

from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.routers import DefaultRouter

from apps.core.api import TenantModelSerializer, TenantViewSet

from . import services
from .models import BankAccount, BankReconciliation, ExpenseClaim


class BankAccountSerializer(TenantModelSerializer):
    class Meta(TenantModelSerializer.Meta):
        model = BankAccount


class BankAccountViewSet(TenantViewSet):
    model = BankAccount
    serializer_class = BankAccountSerializer
    filterset_fields = ["is_active", "currency"]
    search_fields = ["name", "bank_name", "account_number"]


class BankReconciliationSerializer(TenantModelSerializer):
    """Reconciliation serializer with computed balances."""

    bank_account_name = serializers.CharField(source="bank_account.name", read_only=True)

    class Meta(TenantModelSerializer.Meta):
        model = BankReconciliation
        read_only_fields = ("company", "created_by", "created_at", "updated_at", "book_balance", "difference", "status")


class BankReconciliationViewSet(TenantViewSet):
    """Reconciliations; creation computes book balance and difference."""

    model = BankReconciliation
    serializer_class = BankReconciliationSerializer
    filterset_fields = ["status", "bank_account"]
    select_related_fields = ("bank_account",)

    def perform_create(self, serializer):
        company = self.get_company()
        bank_account = serializer.validated_data.get("bank_account")
        if company is None or bank_account is None or bank_account.company_id != company.pk:
            raise serializers.ValidationError({"bank_account": ["Select a bank account of the active company."]})
        reconciliation = services.reconcile_bank_account(
            bank_account,
            serializer.validated_data.get("statement_date"),
            serializer.validated_data.get("closing_balance"),
            notes=serializer.validated_data.get("notes", ""),
            user=self.request.user,
        )
        serializer.instance = reconciliation


class ExpenseClaimSerializer(TenantModelSerializer):
    """Expense claim serializer."""

    employee_name = serializers.CharField(source="employee.full_name", read_only=True, default="")

    class Meta(TenantModelSerializer.Meta):
        model = ExpenseClaim
        read_only_fields = ("company", "created_by", "created_at", "updated_at", "number", "status", "approved_by", "approved_at", "paid_at", "journal_entry")


class ExpenseClaimViewSet(TenantViewSet):
    """Expense claims with approve/reject/pay actions."""

    model = ExpenseClaim
    serializer_class = ExpenseClaimSerializer
    filterset_fields = ["status", "category", "employee"]
    search_fields = ["number", "title", "description"]
    ordering_fields = ["expense_date", "amount"]
    action_permissions = {"approve": "finance.update", "reject": "finance.update", "pay": "finance.update"}

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        """Approve the claim and post the expense journal."""
        claim = services.approve_expense_claim(self.get_object(), request.user)
        return Response(self.get_serializer(claim).data)

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        """Reject the claim."""
        claim = services.reject_expense_claim(self.get_object(), request.user)
        return Response(self.get_serializer(claim).data)

    @action(detail=True, methods=["post"])
    def pay(self, request, pk=None):
        """Mark the approved claim as paid."""
        claim = services.pay_expense_claim(self.get_object(), request.user)
        return Response(self.get_serializer(claim).data)


router = DefaultRouter()
router.register("finance/bank-accounts", BankAccountViewSet, basename="finance-bank-accounts")
router.register("finance/reconciliations", BankReconciliationViewSet, basename="finance-reconciliations")
router.register("finance/expense-claims", ExpenseClaimViewSet, basename="finance-expense-claims")
