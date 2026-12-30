"""Admin configuration for assets."""

from django.contrib import admin

from .models import Asset, AssetAssignment, AssetCategory, AssetHistory, AssetMaintenance


@admin.register(Asset)
class AssetAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "category", "status", "purchase_cost", "current_value", "company")
    list_filter = ("status", "category", "company")
    search_fields = ("code", "name", "serial_number")


class GenericAssetAdmin(admin.ModelAdmin):
    list_per_page = 25
    list_filter = ("company",)


for _model in [AssetCategory, AssetAssignment, AssetMaintenance, AssetHistory]:
    admin.site.register(_model, GenericAssetAdmin)
