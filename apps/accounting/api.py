"""REST API for accounting: chart of accounts, journals, budgets and reports."""

from datetime import date

from django.urls import path
from rest_framework import serializers, status
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.routers import DefaultRouter
from rest_framework.views import APIView

from apps.core.api import TenantModelSerializer, TenantViewSet, resolve_company

from . import services
from .models import Account, Budget, JournalEntry, JournalLine


class AccountSerializer(TenantModelSerializer):
    """Chart of accounts serializer."""

    class Meta(TenantModelSerializer.Meta):
        model = Account


class JournalLineSerializer(TenantModelSerializer):
    """Journal line serializer."""

    account_code = serializers.CharField(source="account.code", read_only=True)
    account_name = serializers.CharField(source="account.name", read_only=True)

    class Meta(TenantModelSerializer.Meta):
        model = JournalLine
        fields = ("id", "account", "account_code", "account_name", "description", "debit", "credit")
        read_only_fields = ("id",)


class JournalLineInputSerializer(serializers.Serializer):
    """Input line for creating a journal entry."""

    account = serializers.PrimaryKeyRelatedField(queryset=Account.all_objects.all())
    debit = serializers.DecimalField(max_digits=16, decimal_places=2, required=False, default=0)
    credit = serializers.DecimalField(max_digits=16, decimal_places=2, required=False, default=0)
    description = serializers.CharField(required=False, allow_blank=True, default="")


class JournalEntrySerializer(TenantModelSerializer):
    """Journal entry with nested lines."""

    lines = JournalLineSerializer(many=True, read_only=True)
    input_lines = JournalLineInputSerializer(many=True, write_only=True, required=False)

    class Meta(TenantModelSerializer.Meta):
        model = JournalEntry
        read_only_fields = ("company", "created_by", "created_at", "updated_at", "number", "status", "posted_at", "posted_by", "source")


class JournalEntryViewSet(TenantViewSet):
    """Journal entries. Create with nested lines; post with the post action."""

    model = JournalEntry
    serializer_class = JournalEntrySerializer
    filterset_fields = ["status", "source", "date"]
    search_fields = ["number", "description", "reference"]
    ordering_fields = ["date", "number", "created_at"]
    prefetch_related_fields = ("lines", "lines__account")
    action_permissions = {"post": "accounting.update"}

    def create(self, request, *args, **kwargs):
        """Create a draft journal entry from nested lines."""
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        company = self.get_company()
        if company is None:
            return Response({"detail": "No company in scope."}, status=400)
        lines = data.pop("input_lines", None) or []
        try:
            entry = services.create_journal(
                company=company,
                date_=data.get("date"),
                description=data.get("description", ""),
                lines=lines,
                user=request.user,
                reference=data.get("reference", ""),
                source="manual",
                post=False,
            )
        except Exception as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(self.get_serializer(entry).data, status=status.HTTP_201_CREATED)

    def perform_update(self, serializer):
        instance = self.get_object()
        if instance.status != "draft":
            raise ValidationError({"detail": "Only draft journal entries can be edited."})
        serializer.save()

    def perform_destroy(self, instance):
        if instance.status != "draft":
            raise ValidationError({"detail": "Only draft journal entries can be deleted."})
        instance.delete()

    @action(detail=True, methods=["post"])
    def post(self, request, pk=None):
        """Post a draft journal entry to the ledger."""
        entry = services.post_journal(self.get_object(), request.user)
        return Response(self.get_serializer(entry).data)


class BudgetSerializer(TenantModelSerializer):
    """Budget serializer with live actual/variance figures."""

    account_name = serializers.CharField(source="account.name", read_only=True)

    class Meta(TenantModelSerializer.Meta):
        model = Budget

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data["actual"] = str(services.budget_vs_actual(instance)["actual"])
        return data


class BudgetViewSet(TenantViewSet):
    """Budgets."""

    model = Budget
    serializer_class = BudgetSerializer
    filterset_fields = ["account", "fiscal_year"]
    search_fields = ["name"]
    select_related_fields = ("account",)


class AccountViewSet(TenantViewSet):
    """Chart of accounts."""

    model = Account
    serializer_class = AccountSerializer
    filterset_fields = ["account_type", "is_active", "parent"]
    search_fields = ["code", "name"]
    ordering_fields = ["code", "name"]
    action_permissions = {"seed": "accounting.create"}

    @action(detail=False, methods=["post"])
    def seed(self, request):
        """Create the standard chart of accounts for the active company."""
        company = self.get_company()
        if company is None:
            return Response({"detail": "No company in scope."}, status=400)
        accounts = services.seed_chart_of_accounts(company)
        return Response({"detail": "Chart of accounts ready.", "created": len(accounts)})


def _parse_date(value):
    """Parse an ISO date query parameter."""
    if not value:
        return None
    return date.fromisoformat(value)


class TrialBalanceView(APIView):
    """Trial balance report."""

    def get(self, request):
        company = resolve_company(request)
        if company is None:
            return Response({"detail": "No company in scope."}, status=400)
        return Response(services.trial_balance(company, _parse_date(request.query_params.get("as_of"))))


class ProfitLossView(APIView):
    """Profit and loss statement."""

    def get(self, request):
        company = resolve_company(request)
        if company is None:
            return Response({"detail": "No company in scope."}, status=400)
        return Response(services.profit_and_loss(company, _parse_date(request.query_params.get("start")), _parse_date(request.query_params.get("end"))))


class BalanceSheetView(APIView):
    """Balance sheet report."""

    def get(self, request):
        company = resolve_company(request)
        if company is None:
            return Response({"detail": "No company in scope."}, status=400)
        return Response(services.balance_sheet(company, _parse_date(request.query_params.get("as_of"))))


class CashFlowView(APIView):
    """Cash flow statement."""

    def get(self, request):
        company = resolve_company(request)
        if company is None:
            return Response({"detail": "No company in scope."}, status=400)
        return Response(services.cash_flow(company, _parse_date(request.query_params.get("start")), _parse_date(request.query_params.get("end"))))


class GeneralLedgerView(APIView):
    """General ledger for one account."""

    def get(self, request):
        company = resolve_company(request)
        account = Account.all_objects.filter(pk=request.query_params.get("account"), company=company).first() if company else None
        if account is None:
            return Response({"account": ["Select a valid account of the active company."]}, status=400)
        ledger = services.general_ledger(account, _parse_date(request.query_params.get("start")), _parse_date(request.query_params.get("end")))
        return Response(
            {
                "account": {"id": account.pk, "code": account.code, "name": account.name},
                "closing": ledger["closing"],
                "rows": ledger["rows"],
            }
        )


router = DefaultRouter()
router.register("accounting/accounts", AccountViewSet, basename="accounting-accounts")
router.register("accounting/journal-entries", JournalEntryViewSet, basename="accounting-journal-entries")
router.register("accounting/budgets", BudgetViewSet, basename="accounting-budgets")

urlpatterns = [
    path("accounting/reports/trial-balance/", TrialBalanceView.as_view(), name="api_trial_balance"),
    path("accounting/reports/profit-loss/", ProfitLossView.as_view(), name="api_profit_loss"),
    path("accounting/reports/balance-sheet/", BalanceSheetView.as_view(), name="api_balance_sheet"),
    path("accounting/reports/cash-flow/", CashFlowView.as_view(), name="api_cash_flow"),
    path("accounting/reports/general-ledger/", GeneralLedgerView.as_view(), name="api_general_ledger"),
]
