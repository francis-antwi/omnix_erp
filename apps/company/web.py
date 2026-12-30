"""Web URLs and module registry for the company app."""

from django.urls import path

from apps.core.crud import crud_urlpatterns
from apps.core.registry import Module, register_modules

from .models import Branch, FiscalYear
from .views import CompanyProfileView

MODULES = register_modules(
    [
        Module(
            app_label="company",
            slug="branches",
            model=Branch,
            label="Branch",
            icon="bi-diagram-3",
            fields=["name", "code", "address", "city", "phone", "email", "manager_name", "is_head_office", "is_active"],
            columns=[("name", "Name"), ("code", "Code"), ("city", "City"), ("manager_name", "Manager"), ("is_active", "Active")],
            search_fields=["name", "code", "city"],
            description="Company offices and branches.",
        ),
        Module(
            app_label="company",
            slug="fiscal-years",
            model=FiscalYear,
            label="Fiscal Year",
            icon="bi-calendar-range",
            fields=["name", "start_date", "end_date", "is_closed"],
            columns=[("name", "Name"), ("start_date", "Start"), ("end_date", "End"), ("is_closed", "Closed")],
            search_fields=["name"],
            description="Accounting periods.",
        ),
    ]
)

urlpatterns = [
    path("profile/", CompanyProfileView.as_view(), name="company_profile"),
] + crud_urlpatterns(MODULES)
