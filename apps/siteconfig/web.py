"""Web URLs for site configuration."""

from apps.core.crud import crud_urlpatterns
from apps.core.registry import Module, register_modules

from .models import SiteSetting

app_name = "siteconfig"

MODULES = register_modules(
    [
        Module(
            app_label="siteconfig",
            slug="settings",
            model=SiteSetting,
            label="Site Setting",
            icon="bi-sliders",
            columns=[("site_name", "Site name"), ("primary_color", "Primary colour"), ("default_theme", "Theme"), ("enable_ai", "AI"), ("enable_registration", "Registration")],
            search_fields=["site_name"],
            description="Branding and feature switches per company.",
        ),
    ]
)

urlpatterns = crud_urlpatterns(MODULES)
