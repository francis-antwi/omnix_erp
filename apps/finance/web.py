"""Web URLs and module registry for finance."""

from apps.core.crud import crud_urlpatterns
from apps.core.registry import Module, register_modules

from . import services
from .models import BankAccount, BankReconciliation, ExpenseClaim

app_name = "finance"


def create_reconciliation(form, request):
    """Create a reconciliation from the generic module using the finance service."""
    data = form.cleaned_data
    return services.reconcile_bank_account(data["bank_account"], data.get("statement_date"), data["closing_balance"], notes=data.get("notes", ""), user=request.user)


MODULES = register_modules(
    [
        Module(app_label="finance", slug="bank-accounts", model=BankAccount, label="Bank Account", icon="bi-bank", search_fields=["name", "bank_name", "account_number"]),
        Module(app_label="finance", slug="reconciliations", model=BankReconciliation, label="Bank Reconciliation", icon="bi-check2-circle", read_only=True, columns=[("bank_account", "Account"), ("statement_date", "Date"), ("closing_balance", "Statement"), ("book_balance", "Book"), ("difference", "Difference"), ("status", "Status")], search_fields=["bank_account__name"]),
        Module(app_label="finance", slug="expense-claims", model=ExpenseClaim, label="Expense Claim", icon="bi-receipt", columns=[("number", "Number"), ("title", "Title"), ("employee", "Employee"), ("category", "Category"), ("amount", "Amount"), ("status", "Status")], search_fields=["number", "title"]),
    ]
)

urlpatterns = crud_urlpatterns(MODULES)
