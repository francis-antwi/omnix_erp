"""Web URLs and module registry for assets."""

from apps.core.crud import crud_urlpatterns
from apps.core.registry import Module, register_modules

from .models import Asset, AssetAssignment, AssetCategory, AssetMaintenance
from .views import AssetDetailView

app_name = "assets"

MODULES = register_modules(
    [
        Module(app_label="assets", slug="assets", model=Asset, label="Asset", icon="bi-pc-display", detail_view=AssetDetailView, search_fields=["name", "code", "serial_number", "location"]),
        Module(app_label="assets", slug="categories", model=AssetCategory, label="Asset Category", icon="bi-collection", search_fields=["name"]),
        Module(app_label="assets", slug="assignments", model=AssetAssignment, label="Asset Assignment", icon="bi-person-check", read_only=True, search_fields=["asset__name", "employee__first_name"]),
        Module(app_label="assets", slug="maintenance", model=AssetMaintenance, label="Asset Maintenance", icon="bi-tools", search_fields=["description", "vendor"]),
    ]
)

urlpatterns = crud_urlpatterns(MODULES)
