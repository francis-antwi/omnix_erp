"""Versioned API URL map (/api/v1/). Each app exposes a DRF router and optional urlpatterns."""

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.accounting import api as accounting_api
from apps.accounts import api as accounts_api
from apps.analytics import api as analytics_api
from apps.assets import api as assets_api
from apps.audit import api as audit_api
from apps.calendar import api as calendar_api
from apps.company import api as company_api
from apps.core import api_foundations as core_foundations_api
from apps.crm import api as crm_api
from apps.customers import api as customers_api
from apps.documents import api as documents_api
from apps.finance import api as finance_api
from apps.fleet import api as fleet_api
from apps.helpdesk import api as helpdesk_api
from apps.hr import api as hr_api
from apps.integrations import api as integrations_api
from apps.inventory import api as inventory_api
from apps.messaging import api as messaging_api
from apps.notifications import api as notifications_api
from apps.payroll import api as payroll_api
from apps.pos import api as pos_api
from apps.procurement import api as procurement_api
from apps.projects import api as projects_api
from apps.reports import api as reports_api
from apps.sales import api as sales_api
from apps.siteconfig import api as siteconfig_api
from apps.suppliers import api as suppliers_api
from apps.visitors import api as visitors_api
from apps.warehouse import api as warehouse_api

API_MODULES = [
    accounts_api, company_api, core_foundations_api, siteconfig_api, audit_api, hr_api, payroll_api, customers_api, suppliers_api,
    crm_api, warehouse_api, inventory_api, procurement_api, accounting_api, finance_api, sales_api, pos_api,
    projects_api, helpdesk_api, assets_api, fleet_api, visitors_api, documents_api, notifications_api,
    messaging_api, calendar_api, reports_api, integrations_api, analytics_api,
]

# Aggregated router for all model viewsets.
router = DefaultRouter()
for module in API_MODULES:
    module_router = getattr(module, "router", None)
    if module_router is not None:
        router.registry.extend(module_router.registry)

# Non-router views (auth, reports, forecasts, actions) exposed as plain paths.
extra_urlpatterns = []
for module in API_MODULES:
    extra_urlpatterns.extend(getattr(module, "urlpatterns", []))

api_v1_patterns = extra_urlpatterns + router.urls

urlpatterns = [
    path("v1/", include((api_v1_patterns, "api"), namespace="v1")),
]
