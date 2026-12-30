"""Web URLs for customers."""

from apps.core.crud import crud_urlpatterns
from apps.core.registry import Module, register_modules
from apps.core.search import register_search

from .models import Customer

app_name = "customers"

MODULES = register_modules(
    [
        Module(
            app_label="customers",
            slug="customers",
            model=Customer,
            label="Customer",
            icon="bi-person-lines-fill",
            columns=[("name", "Name"), ("customer_type", "Type"), ("email", "Email"), ("phone", "Phone"), ("city", "City"), ("is_active", "Active")],
            search_fields=["name", "email", "phone", "contact_person"],
            description="Customers and their contact details.",
        ),
    ]
)

register_search(Customer, ["name", "email", "phone", "contact_person"], "Customers", "customers_customers_detail", "customers")

urlpatterns = crud_urlpatterns(MODULES)
