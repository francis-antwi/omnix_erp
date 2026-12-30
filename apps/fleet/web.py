"""Web URLs and module registry for fleet."""

from apps.core.crud import crud_urlpatterns
from apps.core.registry import Module, register_modules

from .models import Driver, FuelLog, Trip, Vehicle, VehicleMaintenance

app_name = "fleet"

MODULES = register_modules(
    [
        Module(app_label="fleet", slug="vehicles", model=Vehicle, label="Vehicle", icon="bi-truck-front", search_fields=["name", "plate_number", "make", "model_name"]),
        Module(app_label="fleet", slug="drivers", model=Driver, label="Driver", icon="bi-person-badge", search_fields=["name", "license_number"]),
        Module(app_label="fleet", slug="fuel-logs", model=FuelLog, label="Fuel Log", icon="bi-fuel-pump", search_fields=["station", "vehicle__plate_number"]),
        Module(app_label="fleet", slug="maintenance", model=VehicleMaintenance, label="Vehicle Maintenance", icon="bi-wrench-adjustable", search_fields=["description", "vendor"]),
        Module(app_label="fleet", slug="trips", model=Trip, label="Trip", icon="bi-signpost-split", search_fields=["origin", "destination", "purpose"]),
    ]
)

urlpatterns = crud_urlpatterns(MODULES)
