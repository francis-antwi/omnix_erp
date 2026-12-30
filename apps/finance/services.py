"""Finance services: bank reconciliation and expense claim approval with ledger postings."""

from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.accounting import services as accounting
from apps.core.exceptions import BusinessRuleError

from .models import BankAccount, BankReconciliation, ExpenseClaim

CATEGORY_ACCOUNT = {"travel": "5210", "utilities": "5300", "supplies": "5400", "rent": "5200"}


def expense_account_code(category: str) -> str:
    """Map an expense claim category to a general ledger account code."""
    return CATEGORY_ACCOUNT.get(category, "5900")


def bank_book_balance(bank_account: BankAccount) -> Decimal:
    """Return the ledger balance of the bank account's GL account."""
    account = bank_account.gl_account or accounting.get_account(bank_account.company, "1010")
    return accounting.account_balance(account)


@transaction.atomic
def reconcile_bank_account(bank_account: BankAccount, statement_date, closing_balance, notes="", user=None) -> BankReconciliation:
    """Compare a statement closing balance with the ledger and store the reconciliation."""
    closing = Decimal(closing_balance)
    book = bank_book_balance(bank_account)
    difference = (closing - book).quantize(Decimal("0.01"))
    return BankReconciliation.all_objects.create(
        company=bank_account.company,
        bank_account=bank_account,
        statement_date=statement_date or timezone.localdate(),
        closing_balance=closing,
        book_balance=book,
        difference=difference,
        status="reconciled" if difference == 0 else "open",
        notes=notes,
        created_by=user if (user is not None and getattr(user, "is_authenticated", False)) else None,
    )


@transaction.atomic
def approve_expense_claim(claim: ExpenseClaim, user=None) -> ExpenseClaim:
    """Approve a claim and post it: expense (debit) against cash (credit)."""
    if claim.status not in {"draft", "submitted"}:
        raise BusinessRuleError(f"Only draft or submitted expense claims can be approved (current status: {claim.status}).")
    if claim.amount <= 0:
        raise BusinessRuleError("Claim amount must be greater than zero.")
    company = claim.company
    entry = accounting.create_journal(
        company=company,
        date_=claim.expense_date,
        description=f"Expense claim {claim.number} - {claim.title}",
        lines=[
            {"account": accounting.get_account(company, expense_account_code(claim.category)), "debit": claim.amount, "credit": Decimal("0"), "description": claim.title},
            {"account": accounting.get_account(company, "1000"), "debit": Decimal("0"), "credit": claim.amount, "description": f"Reimbursement {claim.number}"},
        ],
        reference=claim.number,
        source="finance",
        user=user,
        post=True,
    )
    claim.journal_entry = entry
    claim.status = "approved"
    claim.approved_by = user if (user is not None and getattr(user, "is_authenticated", False)) else None
    claim.approved_at = timezone.now()
    claim.save(update_fields=["journal_entry", "status", "approved_by", "approved_at", "updated_at"])
    return claim


@transaction.atomic
def reject_expense_claim(claim: ExpenseClaim, user=None) -> ExpenseClaim:
    """Reject a draft or submitted expense claim."""
    if claim.status not in {"draft", "submitted"}:
        raise BusinessRuleError(f"Only draft or submitted expense claims can be rejected (current status: {claim.status}).")
    claim.status = "rejected"
    claim.approved_by = user if (user is not None and getattr(user, "is_authenticated", False)) else None
    claim.approved_at = timezone.now()
    claim.save(update_fields=["status", "approved_by", "approved_at", "updated_at"])
    return claim


@transaction.atomic
def pay_expense_claim(claim: ExpenseClaim, user=None) -> ExpenseClaim:
    """Mark an approved claim as reimbursed."""
    if claim.status != "approved":
        raise BusinessRuleError("Only approved expense claims can be marked paid.")
    claim.status = "paid"
    claim.paid_at = timezone.now()
    claim.save(update_fields=["status", "paid_at", "updated_at"])
    return claim
