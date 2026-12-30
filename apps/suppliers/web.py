"""Web URLs for suppliers."""

from apps.core.crud import crud_urlpatterns
from apps.core.registry import Module, register_modules
from apps.core.search import register_search

from .models import Supplier

app_name = "suppliers"

MODULES = register_modules(
    [
        Module(
            app_label="suppliers",
            slug="suppliers",
            model=Supplier,
            label="Supplier",
            icon="bi-truck",
            columns=[("name", "Name"), ("contact_person", "Contact"), ("email", "Email"), ("phone", "Phone"), ("rating", "Rating"), ("is_active", "Active")],
            search_fields=["name", "email", "phone", "contact_person"],
            description="Vendors and their contact details.",
        ),
    ]
)

register_search(Supplier, ["name", "email", "phone", "contact_person"], "Suppliers", "suppliers_suppliers_detail", "suppliers")

urlpatterns = crud_urlpatterns(MODULES)
