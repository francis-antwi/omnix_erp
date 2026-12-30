"""Admin configuration for reports."""

from django.contrib import admin

from .models import ReportSchedule


@admin.register(ReportSchedule)
class ReportScheduleAdmin(admin.ModelAdmin):
    list_display = ("name", "report_type", "fmt", "frequency", "is_active", "next_run", "last_run", "company")
    list_filter = ("report_type", "frequency", "is_active", "company")
