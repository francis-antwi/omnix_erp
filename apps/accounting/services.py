"""Double-entry accounting services and financial reports.

All postings go through ``create_journal`` / ``post_journal`` which refuse
unbalanced entries, so the general ledger always stays in balance.
"""

from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.core.exceptions import BusinessRuleError, UnbalancedJournalError
from apps.core.utils import next_number

from .models import Account, Budget, JournalEntry, JournalLine

TWO = Decimal("0.01")
ZERO = Decimal("0.00")

STANDARD_ACCOUNTS = [
    ("1000", "Cash", "asset"),
    ("1010", "Bank", "asset"),
    ("1100", "Accounts Receivable", "asset"),
    ("1150", "Employee Loans Receivable", "asset"),
    ("1200", "Inventory", "asset"),
    ("1500", "Fixed Assets", "asset"),
    ("2000", "Accounts Payable", "liability"),
    ("2100", "Sales Tax Payable", "liability"),
    ("2200", "Payroll Payables", "liability"),
    ("2300", "Other Payables", "liability"),
    ("3000", "Share Capital", "equity"),
    ("3100", "Retained Earnings", "equity"),
    ("4000", "Sales Revenue", "income"),
    ("4200", "Other Income", "income"),
    ("5000", "Cost of Goods Sold", "expense"),
    ("5100", "Salaries Expense", "expense"),
    ("5200", "Rent Expense", "expense"),
    ("5210", "Fuel and Travel", "expense"),
    ("5300", "Utilities Expense", "expense"),
    ("5400", "Office Supplies", "expense"),
    ("5500", "Depreciation Expense", "expense"),
    ("5900", "General Expense", "expense"),
]


def q(value) -> Decimal:
    """Round a money value to two decimal places."""
    return Decimal(value or 0).quantize(TWO, rounding=ROUND_HALF_UP)


def seed_chart_of_accounts(company) -> dict:
    """Create the standard chart of accounts for a company and return code -> account."""
    accounts = {}
    for code, name, account_type in STANDARD_ACCOUNTS:
        account, _ = Account.all_objects.get_or_create(
            company=company,
            code=code,
            defaults={"name": name, "account_type": account_type},
        )
        accounts[code] = account
    return accounts


def get_account(company, code: str) -> Account:
    """Return the account with the given code, creating default accounts if missing."""
    account = Account.all_objects.filter(company=company, code=code).first()
    if account is None:
        seed_chart_of_accounts(company)
        account = Account.all_objects.filter(company=company, code=code).first()
    if account is None:
        raise BusinessRuleError(f"Account {code} is not configured for this company.")
    return account


def cash_accounts(company):
    """Return the cash and bank accounts used for cash-flow calculations."""
    return Account.all_objects.filter(company=company, code__in=["1000", "1010"])


@transaction.atomic
def create_journal(company, date_, description, lines, user=None, reference="", source="manual", post=True) -> JournalEntry:
    """Create a balanced journal entry with its lines.

    ``lines`` is a list of dicts with keys account, debit, credit and optional description.
    Raises UnbalancedJournalError when debits and credits differ.
    """
    if not lines:
        raise BusinessRuleError("A journal entry needs at least two lines.")
    if len(lines) < 2:
        raise BusinessRuleError("A journal entry needs at least two lines.")
    total_debit = ZERO
    total_credit = ZERO
    prepared = []
    for raw in lines:
        account = raw.get("account")
        if isinstance(account, int):
            account = Account.all_objects.filter(pk=account).first()
        if account is None or account.company_id != company.pk:
            raise BusinessRuleError("Every journal line must reference an account of the same company.")
        debit = q(raw.get("debit", 0))
        credit = q(raw.get("credit", 0))
        if debit < 0 or credit < 0:
            raise BusinessRuleError("Debit and credit amounts cannot be negative.")
        if debit == 0 and credit == 0:
            raise BusinessRuleError("Each journal line needs a debit or a credit amount.")
        if debit > 0 and credit > 0:
            raise BusinessRuleError("A journal line cannot have both debit and credit amounts.")
        total_debit += debit
        total_credit += credit
        prepared.append({"account": account, "debit": debit, "credit": credit, "description": raw.get("description", "")})
    total_debit = q(total_debit)
    total_credit = q(total_credit)
    if total_debit != total_credit:
        raise UnbalancedJournalError(f"Journal is not balanced: debits {total_debit} != credits {total_credit}.")
    if total_debit == 0:
        raise BusinessRuleError("Journal total must be greater than zero.")
    entry = JournalEntry.all_objects.create(
        company=company,
        number=next_number(JournalEntry, "number", "JE-", company),
        date=date_ or timezone.localdate(),
        description=(description or "")[:255],
        reference=(reference or "")[:80],
        source=source,
        status="draft",
        created_by=user if (user is not None and getattr(user, "is_authenticated", False)) else None,
    )
    JournalLine.all_objects.bulk_create(
        [
            JournalLine(company=company, journal=entry, account=line["account"], debit=line["debit"], credit=line["credit"], description=line["description"][:200])
            for line in prepared
        ]
    )
    if post:
        post_journal(entry, user)
    return entry


@transaction.atomic
def post_journal(entry: JournalEntry, user=None) -> JournalEntry:
    """Post a draft journal entry after re-validating the double-entry balance."""
    if entry.status == "posted":
        raise BusinessRuleError("This journal entry is already posted.")
    if entry.status == "void":
        raise BusinessRuleError("A void journal entry cannot be posted.")
    totals = entry.lines.aggregate(debit=Sum("debit"), credit=Sum("credit"))
    debit = q(totals["debit"] or 0)
    credit = q(totals["credit"] or 0)
    if entry.lines.count() < 2:
        raise BusinessRuleError("A journal entry needs at least two lines.")
    if debit != credit:
        raise UnbalancedJournalError(f"Journal is not balanced: debits {debit} != credits {credit}.")
    if debit == 0:
        raise BusinessRuleError("Journal total must be greater than zero.")
    entry.status = "posted"
    entry.posted_at = timezone.now()
    entry.posted_by = user if (user is not None and getattr(user, "is_authenticated", False)) else None
    entry.save(update_fields=["status", "posted_at", "posted_by", "updated_at"])
    return entry


# ------------------------------------------------------------- balances ----
def _posted_lines(company, start=None, end=None):
    qs = JournalLine.all_objects.filter(company=company, journal__status="posted")
    if start:
        qs = qs.filter(journal__date__gte=start)
    if end:
        qs = qs.filter(journal__date__lte=end)
    return qs


def account_balance(account: Account, start=None, end=None) -> Decimal:
    """Return the raw (debit minus credit) balance of an account over a period."""
    totals = _posted_lines(account.company, start, end).filter(account=account).aggregate(debit=Sum("debit"), credit=Sum("credit"))
    return q((totals["debit"] or 0) - (totals["credit"] or 0))


def trial_balance(company, as_of: date | None = None) -> dict:
    """Return debit and credit balances per account plus totals."""
    rows_qs = (
        _posted_lines(company, end=as_of)
        .values("account__id", "account__code", "account__name", "account__account_type")
        .annotate(debit=Sum("debit"), credit=Sum("credit"))
        .order_by("account__code")
    )
    rows = []
    total_debit = ZERO
    total_credit = ZERO
    for row in rows_qs:
        net = q((row["debit"] or 0) - (row["credit"] or 0))
        if net == 0:
            continue
        debit = net if net > 0 else ZERO
        credit = -net if net < 0 else ZERO
        rows.append({"account_id": row["account__id"], "code": row["account__code"], "name": row["account__name"], "type": row["account__account_type"], "debit": debit, "credit": credit})
        total_debit += debit
        total_credit += credit
    return {"rows": rows, "total_debit": q(total_debit), "total_credit": q(total_credit), "balanced": q(total_debit) == q(total_credit), "as_of": as_of}


def profit_and_loss(company, start: date | None = None, end: date | None = None) -> dict:
    """Return income and expense account balances with net profit for a period."""
    rows_qs = (
        _posted_lines(company, start, end)
        .filter(account__account_type__in=["income", "expense"])
        .values("account__id", "account__code", "account__name", "account__account_type")
        .annotate(debit=Sum("debit"), credit=Sum("credit"))
        .order_by("account__code")
    )
    income_rows, expense_rows = [], []
    total_income = ZERO
    total_expense = ZERO
    for row in rows_qs:
        raw = q((row["debit"] or 0) - (row["credit"] or 0))
        if row["account__account_type"] == "income":
            amount = -raw
            if amount != 0:
                total_income += amount
                income_rows.append({"code": row["account__code"], "name": row["account__name"], "amount": amount})
        else:
            amount = raw
            if amount != 0:
                total_expense += amount
                expense_rows.append({"code": row["account__code"], "name": row["account__name"], "amount": amount})
    net_profit = q(total_income - total_expense)
    return {
        "income": income_rows,
        "expenses": expense_rows,
        "total_income": q(total_income),
        "total_expense": q(total_expense),
        "net_profit": net_profit,
        "start": start,
        "end": end,
    }


def balance_sheet(company, as_of: date | None = None) -> dict:
    """Return assets, liabilities and equity (including retained earnings) at a date."""
    rows_qs = (
        _posted_lines(company, end=as_of)
        .values("account__code", "account__name", "account__account_type")
        .annotate(debit=Sum("debit"), credit=Sum("credit"))
        .order_by("account__code")
    )
    groups = {"asset": [], "liability": [], "equity": []}
    totals = {"asset": ZERO, "liability": ZERO, "equity": ZERO}
    income_total = ZERO
    expense_total = ZERO
    for row in rows_qs:
        raw = q((row["debit"] or 0) - (row["credit"] or 0))
        account_type = row["account__account_type"]
        if account_type in groups:
            amount = raw if account_type == "asset" else -raw
            if amount != 0:
                groups[account_type].append({"code": row["account__code"], "name": row["account__name"], "amount": amount})
                totals[account_type] += amount
        elif account_type == "income":
            income_total += -raw
        elif account_type == "expense":
            expense_total += raw
    retained = q(income_total - expense_total)
    total_equity = q(totals["equity"] + retained)
    total_assets = q(totals["asset"])
    total_liabilities = q(totals["liability"])
    return {
        "assets": groups["asset"],
        "liabilities": groups["liability"],
        "equity": groups["equity"],
        "total_assets": total_assets,
        "total_liabilities": total_liabilities,
        "retained_earnings": retained,
        "total_equity": total_equity,
        "total_liabilities_and_equity": q(total_liabilities + total_equity),
        "balanced": total_assets == q(total_liabilities + total_equity),
        "as_of": as_of,
    }


def general_ledger(account: Account, start: date | None = None, end: date | None = None) -> dict:
    """Return posted journal lines for an account with a running balance."""
    lines = (
        JournalLine.all_objects.filter(account=account, journal__status="posted")
        .select_related("journal")
        .order_by("journal__date", "journal_id", "id")
    )
    if start:
        lines = lines.filter(journal__date__gte=start)
    if end:
        lines = lines.filter(journal__date__lte=end)
    running = ZERO
    rows = []
    for line in lines:
        running += q(line.debit - line.credit)
        rows.append({"date": line.journal.date, "journal": line.journal.number, "description": line.description or line.journal.description, "debit": line.debit, "credit": line.credit, "balance": running})
    return {"account": account, "rows": rows, "closing": running}


def cash_flow(company, start: date | None = None, end: date | None = None) -> dict:
    """Simplified cash flow statement based on movements of cash and bank accounts."""
    cash = list(cash_accounts(company))
    cash_ids = [a.pk for a in cash]
    opening = ZERO
    if start:
        totals_before = _posted_lines(company, end=None).filter(account_id__in=cash_ids, journal__date__lt=start).aggregate(debit=Sum("debit"), credit=Sum("credit"))
        opening = q((totals_before["debit"] or 0) - (totals_before["credit"] or 0))
    lines = _posted_lines(company, start, end).filter(account_id__in=cash_ids).select_related("journal", "account")
    journal_ids = sorted({line.journal_id for line in lines})
    buckets = {"operating": ZERO, "investing": ZERO, "financing": ZERO}
    for journal_id in journal_ids:
        journal_lines = list(
            JournalLine.all_objects.filter(journal_id=journal_id).exclude(account_id__in=cash_ids).select_related("account")
        )
        types = {line.account.account_type for line in journal_lines}
        if types & {"income", "expense"}:
            bucket = "operating"
        elif "asset" in types:
            bucket = "investing"
        elif types & {"liability", "equity"}:
            bucket = "financing"
        else:
            bucket = "operating"
        movement = sum((q(line.debit - line.credit) for line in lines if line.journal_id == journal_id), ZERO)
        buckets[bucket] += movement
    net_change = q(sum(buckets.values(), ZERO))
    return {
        "operating": q(buckets["operating"]),
        "investing": q(buckets["investing"]),
        "financing": q(buckets["financing"]),
        "net_change": net_change,
        "opening": opening,
        "closing": q(opening + net_change),
        "start": start,
        "end": end,
    }


def budget_vs_actual(budget: Budget) -> dict:
    """Compare budgeted amount with actual expense account movement."""
    actual = q(account_balance(budget.account, budget.start_date, budget.end_date))
    variance = q(budget.amount - actual)
    pct = float(round(actual / budget.amount * 100, 2)) if budget.amount else 0.0
    return {"budget": budget.amount, "actual": actual, "variance": variance, "used_percent": pct}
