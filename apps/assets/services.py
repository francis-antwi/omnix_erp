"""Asset services: straight-line depreciation with ledger postings, assignment and maintenance."""

from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.utils import timezone

from apps.accounting import services as accounting
from apps.core.exceptions import BusinessRuleError

from .models import Asset, AssetAssignment, AssetHistory, AssetMaintenance

TWO = Decimal("0.01")
ZERO = Decimal("0.00")


def q(value) -> Decimal:
    return Decimal(value or 0).quantize(TWO, rounding=ROUND_HALF_UP)


def _history(asset: Asset, action: str, description: str = "", user=None) -> AssetHistory:
    return AssetHistory.all_objects.create(
        company=asset.company,
        asset=asset,
        action=action,
        description=description[:255],
        performed_by=user if (user is not None and getattr(user, "is_authenticated", False)) else None,
    )


def annual_depreciation(asset: Asset) -> Decimal:
    """Return the annual straight-line depreciation amount for an asset."""
    cost = Decimal(asset.purchase_cost or 0)
    if cost <= 0:
        return ZERO
    if asset.category is not None:
        rate = Decimal(asset.category.depreciation_rate or 0)
        if rate <= 0 and asset.category.useful_life_years:
            rate = Decimal("100") / Decimal(asset.category.useful_life_years)
    else:
        rate = Decimal("20")
    depreciable = max(ZERO, cost - Decimal(asset.salvage_value or 0))
    return q(depreciable * rate / Decimal("100"))


@transaction.atomic
def run_depreciation(asset: Asset, as_of=None, user=None) -> Decimal:
    """Post one year of depreciation: Dr Depreciation Expense, Cr Fixed Assets."""
    if asset.status in {"disposed", "retired"}:
        raise BusinessRuleError("Retired or disposed assets cannot be depreciated.")
    amount = annual_depreciation(asset)
    floor = Decimal(asset.salvage_value or 0)
    amount = min(amount, q(Decimal(asset.current_value or 0) - floor))
    if amount <= 0:
        raise BusinessRuleError("This asset is already fully depreciated.")
    company = asset.company
    date_ = as_of or timezone.localdate()
    entry = accounting.create_journal(
        company=company,
        date_=date_,
        description=f"Depreciation {asset.code} {asset.name}",
        lines=[
            {"account": accounting.get_account(company, "5500"), "debit": amount, "credit": ZERO, "description": f"Depreciation of {asset.name}"},
            {"account": accounting.get_account(company, "1500"), "debit": ZERO, "credit": amount, "description": "Accumulated depreciation"},
        ],
        reference=asset.code,
        source="assets",
        user=user,
        post=True,
    )
    asset.current_value = q(Decimal(asset.current_value or 0) - amount)
    asset.save(update_fields=["current_value", "updated_at"])
    _history(asset, "depreciation", f"Depreciation {amount} posted in {entry.number}", user)
    return amount


@transaction.atomic
def assign_asset(asset: Asset, employee, notes: str = "", user=None) -> AssetAssignment:
    """Assign an available asset to an employee."""
    if asset.status not in {"available", "in_use"}:
        raise BusinessRuleError("Only available assets can be assigned.")
    if asset.assignments.filter(returned_date__isnull=True).exists():
        raise BusinessRuleError("This asset is already assigned. Return it first.")
    if employee.company_id != asset.company_id:
        raise BusinessRuleError("Employee belongs to a different company.")
    assignment = AssetAssignment.all_objects.create(
        company=asset.company,
        asset=asset,
        employee=employee,
        assigned_date=timezone.localdate(),
        notes=notes,
        created_by=user if (user is not None and getattr(user, "is_authenticated", False)) else None,
    )
    asset.assigned_to = employee
    asset.status = "in_use"
    asset.save(update_fields=["assigned_to", "status", "updated_at"])
    _history(asset, "assigned", f"Assigned to {employee.full_name}", user)
    return assignment


@transaction.atomic
def return_asset(assignment: AssetAssignment, condition: str = "", user=None) -> AssetAssignment:
    """Return an assigned asset to the pool."""
    if assignment.returned_date is not None:
        raise BusinessRuleError("This assignment is already closed.")
    assignment.returned_date = timezone.localdate()
    assignment.condition_on_return = condition[:200]
    assignment.save(update_fields=["returned_date", "condition_on_return", "updated_at"])
    asset = assignment.asset
    asset.assigned_to = None
    asset.status = "available"
    asset.save(update_fields=["assigned_to", "status", "updated_at"])
    _history(asset, "returned", f"Returned by {assignment.employee.full_name}. Condition: {condition or 'n/a'}", user)
    return assignment


@transaction.atomic
def complete_maintenance(maintenance: AssetMaintenance, user=None) -> AssetMaintenance:
    """Complete maintenance: book the cost (Dr expense, Cr cash) and restore the asset to service."""
    if maintenance.status == "completed":
        raise BusinessRuleError("This maintenance job is already completed.")
    asset = maintenance.asset
    if maintenance.cost and maintenance.cost > 0:
        company = asset.company
        entry = accounting.create_journal(
            company=company,
            date_=maintenance.maintenance_date,
            description=f"Maintenance {asset.code} - {maintenance.vendor or 'vendor'}",
            lines=[
                {"account": accounting.get_account(company, "5900"), "debit": maintenance.cost, "credit": ZERO, "description": maintenance.description[:180]},
                {"account": accounting.get_account(company, "1000"), "debit": ZERO, "credit": maintenance.cost, "description": "Maintenance payment"},
            ],
            reference=asset.code,
            source="assets",
            user=user,
            post=True,
        )
        maintenance.journal_entry = entry
    maintenance.status = "completed"
    maintenance.save(update_fields=["status", "journal_entry", "updated_at"])
    if asset.status == "under_maintenance":
        asset.status = "in_use" if asset.assigned_to_id else "available"
        asset.save(update_fields=["status", "updated_at"])
    _history(asset, "maintenance", f"Maintenance completed: {maintenance.description[:150]}", user)
    return maintenance
