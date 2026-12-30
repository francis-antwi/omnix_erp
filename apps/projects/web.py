"""Web URLs and module registry for projects."""

from apps.core.crud import crud_urlpatterns
from apps.core.registry import Module, register_modules

from .models import Milestone, Project, ProjectComment, ProjectExpense, ProjectTask, TimeEntry
from .views import ProjectDetailView

app_name = "projects"

MODULES = register_modules(
    [
        Module(app_label="projects", slug="projects", model=Project, label="Project", icon="bi-kanban", detail_view=ProjectDetailView, search_fields=["name", "code", "manager_name"]),
        Module(app_label="projects", slug="milestones", model=Milestone, label="Milestone", icon="bi-flag", search_fields=["name"]),
        Module(app_label="projects", slug="tasks", model=ProjectTask, label="Project Task", icon="bi-check2-square", search_fields=["title", "description"]),
        Module(app_label="projects", slug="time-entries", model=TimeEntry, label="Time Entry", icon="bi-stopwatch", search_fields=["description"]),
        Module(app_label="projects", slug="expenses", model=ProjectExpense, label="Project Expense", icon="bi-wallet2", search_fields=["title", "category"]),
        Module(app_label="projects", slug="comments", model=ProjectComment, label="Project Comment", icon="bi-chat-left-text", search_fields=["body"]),
    ]
)

urlpatterns = crud_urlpatterns(MODULES)
