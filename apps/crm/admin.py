"""Admin configuration for CRM."""

from django.contrib import admin

from .models import Campaign, Contact, CrmNote, CrmTask, EmailTracking, FollowUp, Lead, Opportunity


@admin.register(Lead)
class LeadAdmin(admin.ModelAdmin):
    list_display = ("name", "company_name", "status", "source", "estimated_value", "assigned_to", "company")
    list_filter = ("status", "source", "company")
    search_fields = ("name", "company_name", "email", "phone")


@admin.register(Opportunity)
class OpportunityAdmin(admin.ModelAdmin):
    list_display = ("name", "customer", "stage", "amount", "probability", "expected_close_date", "company")
    list_filter = ("stage", "company")
    search_fields = ("name",)


class GenericCrmAdmin(admin.ModelAdmin):
    list_per_page = 25
    list_filter = ("company",)


for _model in [Campaign, Contact, FollowUp, CrmTask, CrmNote, EmailTracking]:
    admin.site.register(_model, GenericCrmAdmin)
