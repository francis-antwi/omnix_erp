"""Admin configuration for projects."""

from django.contrib import admin

from .models import Milestone, Project, ProjectComment, ProjectExpense, ProjectTask, TimeEntry


class ProjectTaskInline(admin.TabularInline):
    model = ProjectTask
    extra = 0


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "status", "start_date", "end_date", "budget", "progress", "company")
    list_filter = ("status", "company")
    search_fields = ("code", "name")
    inlines = [ProjectTaskInline]


class GenericProjectAdmin(admin.ModelAdmin):
    list_per_page = 25
    list_filter = ("company",)


for _model in [Milestone, ProjectTask, TimeEntry, ProjectExpense, ProjectComment]:
    admin.site.register(_model, GenericProjectAdmin)
