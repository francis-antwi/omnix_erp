"""Root URL configuration for Omnix."""

from importlib import import_module

from django.contrib import admin
from django.urls import include, path, re_path
from drf_spectacular.views import SpectacularAPIView, SpectacularRedocView, SpectacularSwaggerView
from rest_framework.permissions import AllowAny

from apps.core import views as core_views


def web_urls(prefix: str, module_path: str) -> list:
    """Mount an app's web module twice: namespaced (app_name) and with plain URL names.

    Views and existing links use both forms (for example ``dashboard:home`` and
    ``sales_invoices_detail``), so both reverse lookups must resolve.
    """
    module = import_module(module_path)
    patterns = [path(prefix, include((list(module.urlpatterns), None)))]
    app_name = getattr(module, "app_name", None)
    if app_name:
        patterns.append(path(prefix, include((list(module.urlpatterns), app_name), namespace=app_name)))
    return patterns


urlpatterns = [
    path("healthz", core_views.healthz, name="healthz"),
    path("favicon.ico", core_views.favicon, name="favicon"),
    re_path(r"^media/(?P<path>.*)$", core_views.protected_media, name="media"),
    path("admin/", admin.site.urls),
    path("", core_views.home, name="home"),
    path("search/", core_views.global_search_view, name="global_search"),
    path("search/suggest/", core_views.search_suggest, name="search_suggest"),
    path("modules/<str:app_label>/", core_views.module_hub, name="module_hub"),
]

WEB_MODULES = [
    ("dashboard/", "apps.dashboard.web"),
    ("accounts/", "apps.accounts.web"),
    ("company/", "apps.company.web"),
    ("siteconfig/", "apps.siteconfig.web"),
    ("audit/", "apps.audit.web"),
    ("hr/", "apps.hr.web"),
    ("payroll/", "apps.payroll.web"),
    ("customers/", "apps.customers.web"),
    ("suppliers/", "apps.suppliers.web"),
    ("crm/", "apps.crm.web"),
    ("warehouse/", "apps.warehouse.web"),
    ("inventory/", "apps.inventory.web"),
    ("procurement/", "apps.procurement.web"),
    ("accounting/", "apps.accounting.web"),
    ("finance/", "apps.finance.web"),
    ("sales/", "apps.sales.web"),
    ("pos/", "apps.pos.web"),
    ("projects/", "apps.projects.web"),
    ("helpdesk/", "apps.helpdesk.web"),
    ("assets/", "apps.assets.web"),
    ("fleet/", "apps.fleet.web"),
    ("visitors/", "apps.visitors.web"),
    ("documents/", "apps.documents.web"),
    ("notifications/", "apps.notifications.web"),
    ("messaging/", "apps.messaging.web"),
    ("calendar/", "apps.calendar.web"),
    ("reports/", "apps.reports.web"),
    ("analytics/", "apps.analytics.web"),
    ("integrations/", "apps.integrations.web"),
    ("billing/", "apps.billing.web"),
    ("developer/", "apps.developer.web"),
]
for _prefix, _module_path in WEB_MODULES:
    urlpatterns += web_urls(_prefix, _module_path)

urlpatterns += [
    # OpenAPI schema and docs
    path("api/schema/", SpectacularAPIView.as_view(permission_classes=[AllowAny], authentication_classes=[]), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema", permission_classes=[AllowAny]), name="swagger-ui"),
    path("api/redoc/", SpectacularRedocView.as_view(url_name="schema", permission_classes=[AllowAny]), name="redoc"),
    # REST API v1
    path("api/", include("apps.api.urls")),
]

admin.site.site_header = "Omnix Administration"
admin.site.site_title = "Omnix Admin"
admin.site.index_title = "System administration"
