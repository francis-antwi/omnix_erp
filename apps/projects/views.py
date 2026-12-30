"""Projects web views: project workspace page."""

from apps.core.crud import ModuleDetailView

from . import services


class ProjectDetailView(ModuleDetailView):
    """Project workspace with summary, Kanban columns and Gantt data."""

    template_name = "projects/project_detail.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["summary"] = services.project_summary(self.object)
        context["board"] = services.kanban_board(self.object)
        context["gantt"] = services.gantt_data(self.object)
        context["comments"] = self.object.comments.select_related("author")
        context["milestones"] = self.object.milestones.all()
        return context
