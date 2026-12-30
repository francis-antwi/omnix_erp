"""Web URLs for warehouses."""

from apps.core.crud import crud_urlpatterns
from apps.core.registry import Module, register_modules

from .models import Warehouse

app_name = "warehouse"

MODULES = register_modules(
    [
        Module(
            app_label="warehouse",
            slug="warehouses",
            model=Warehouse,
            label="Warehouse",
            icon="bi-boxes",
            columns=[("name", "Name"), ("code", "Code"), ("city", "City"), ("is_default", "Default"), ("is_active", "Active")],
            search_fields=["name", "code", "city"],
            description="Stock locations.",
        ),
    ]
)

urlpatterns = crud_urlpatterns(MODULES)
