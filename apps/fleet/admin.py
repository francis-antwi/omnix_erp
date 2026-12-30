"""Admin configuration for fleet."""

from django.contrib import admin

from .models import Driver, FuelLog, Trip, Vehicle, VehicleMaintenance


@admin.register(Vehicle)
class VehicleAdmin(admin.ModelAdmin):
    list_display = ("name", "plate_number", "vehicle_type", "status", "odometer", "company")
    list_filter = ("status", "ownership", "company")
    search_fields = ("name", "plate_number", "make")


class GenericFleetAdmin(admin.ModelAdmin):
    list_per_page = 25
    list_filter = ("company",)


for _model in [Driver, FuelLog, VehicleMaintenance, Trip]:
    admin.site.register(_model, GenericFleetAdmin)
