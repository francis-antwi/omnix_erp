"""Warehouse location model."""

from django.db import models

from apps.core.models import TenantModel


class Warehouse(TenantModel):
    """A stock-holding location belonging to a company."""

    name = models.CharField(max_length=150)
    code = models.CharField(max_length=30)
    branch = models.ForeignKey("company.Branch", null=True, blank=True, on_delete=models.SET_NULL, related_name="warehouses")
    address = models.TextField(blank=True)
    city = models.CharField(max_length=100, blank=True)
    manager_name = models.CharField(max_length=150, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    is_default = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    class Meta(TenantModel.Meta):
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["company", "code"], name="uniq_warehouse_code_per_company")]

    def __str__(self):
        return f"{self.name} ({self.code})"

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if self.is_default:
            Warehouse.all_objects.filter(company_id=self.company_id, is_default=True).exclude(pk=self.pk).update(is_default=False)
