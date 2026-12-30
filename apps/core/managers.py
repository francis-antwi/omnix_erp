"""Custom managers. TenantManager enforces company isolation when a tenant context is bound."""

from django.db import models

from .tenancy import NO_COMPANY, get_current_company


class TenantManager(models.Manager):
    """Manager that filters querysets to the active company when one is bound."""

    def get_queryset(self):
        qs = super().get_queryset()
        company = get_current_company()
        if company is NO_COMPANY:
            return qs.none()
        if company is not None:
            qs = qs.filter(company_id=company.pk)
        return qs

    def for_company(self, company):
        """Return an explicit company-scoped queryset regardless of context."""
        return super().get_queryset().filter(company_id=company.pk)

    def across_companies(self):
        """Return an unfiltered queryset (super admin / platform operations only)."""
        return super().get_queryset()


class ActiveManager(models.Manager):
    """Manager that returns active records only."""

    def get_queryset(self):
        return super().get_queryset().filter(is_active=True)
