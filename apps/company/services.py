"""Service functions for company provisioning."""

from datetime import date

from django.db import transaction

from .models import Branch, Company, FiscalYear


@transaction.atomic
def provision_company(company: Company) -> Company:
    """Create the default head office, fiscal year, site settings and chart of accounts."""
    Branch.all_objects.get_or_create(
        company=company,
        code="HQ",
        defaults={"name": "Head Office", "is_head_office": True, "city": company.city or ""},
    )
    year = date.today().year
    if not FiscalYear.all_objects.filter(company=company, name=str(year)).exists():
        FiscalYear.all_objects.create(
            company=company,
            name=str(year),
            start_date=date(year, 1, 1),
            end_date=date(year, 12, 31),
        )
    from apps.accounting.services import seed_chart_of_accounts
    from apps.siteconfig.models import SiteSetting
    from apps.warehouse.models import Warehouse

    Warehouse.all_objects.get_or_create(
        company=company,
        code="WH-001",
        defaults={"name": "Main Warehouse", "city": company.city or "", "is_default": True},
    )
    seed_chart_of_accounts(company)
    SiteSetting.all_objects.get_or_create(company=company, defaults={"site_name": "Omnix ERP", "primary_color": company.primary_color})
    return company
