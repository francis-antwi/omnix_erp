"""REST API for projects."""

from rest_framework.decorators import action
from rest_framework.routers import DefaultRouter
from rest_framework.response import Response

from apps.core.api import TenantModelSerializer, TenantViewSet

from . import services
from .models import Milestone, Project, ProjectComment, ProjectExpense, ProjectTask, TimeEntry


class ProjectSerializer(TenantModelSerializer):
    class Meta(TenantModelSerializer.Meta):
        model = Project


class ProjectViewSet(TenantViewSet):
    """Projects with board, gantt and summary actions."""

    model = Project
    serializer_class = ProjectSerializer
    filterset_fields = ["status", "customer"]
    search_fields = ["name", "code", "manager_name", "description"]
    ordering_fields = ["start_date", "end_date", "budget"]

    @action(detail=True, methods=["get"])
    def board(self, request, pk=None):
        """Kanban board data."""
        return Response(services.kanban_board(self.get_object()))

    @action(detail=True, methods=["get"])
    def gantt(self, request, pk=None):
        """Gantt chart data."""
        return Response(services.gantt_data(self.get_object()))

    @action(detail=True, methods=["get"])
    def summary(self, request, pk=None):
        """Project summary figures."""
        return Response(services.project_summary(self.get_object()))


class MilestoneSerializer(TenantModelSerializer):
    class Meta(TenantModelSerializer.Meta):
        model = Milestone


class ProjectTaskSerializer(TenantModelSerializer):
    class Meta(TenantModelSerializer.Meta):
        model = ProjectTask


class TimeEntrySerializer(TenantModelSerializer):
    class Meta(TenantModelSerializer.Meta):
        model = TimeEntry


class ProjectExpenseSerializer(TenantModelSerializer):
    class Meta(TenantModelSerializer.Meta):
        model = ProjectExpense


class ProjectCommentSerializer(TenantModelSerializer):
    class Meta(TenantModelSerializer.Meta):
        model = ProjectComment


class MilestoneViewSet(TenantViewSet):
    model = Milestone
    serializer_class = MilestoneSerializer
    filterset_fields = ["project", "status"]
    search_fields = ["name"]


class ProjectTaskViewSet(TenantViewSet):
    model = ProjectTask
    serializer_class = ProjectTaskSerializer
    filterset_fields = ["project", "status", "priority", "assigned_to", "milestone"]
    search_fields = ["title", "description"]
    ordering_fields = ["due_date", "priority"]


class TimeEntryViewSet(TenantViewSet):
    model = TimeEntry
    serializer_class = TimeEntrySerializer
    filterset_fields = ["project", "task", "employee", "user", "billable"]
    ordering_fields = ["date", "hours"]

    def perform_create(self, serializer):
        super().perform_create(serializer)
        if serializer.instance and serializer.instance.user_id is None and self.request.user.is_authenticated:
            serializer.instance.user = self.request.user
            serializer.instance.save(update_fields=["user"])


class ProjectExpenseViewSet(TenantViewSet):
    model = ProjectExpense
    serializer_class = ProjectExpenseSerializer
    filterset_fields = ["project"]
    search_fields = ["title", "category"]


class ProjectCommentViewSet(TenantViewSet):
    model = ProjectComment
    serializer_class = ProjectCommentSerializer
    filterset_fields = ["project"]

    def perform_create(self, serializer):
        super().perform_create(serializer)
        if serializer.instance and serializer.instance.author_id is None:
            serializer.instance.author = self.request.user
            serializer.instance.save(update_fields=["author"])


router = DefaultRouter()
router.register("projects", ProjectViewSet, basename="projects")
router.register("projects/milestones", MilestoneViewSet, basename="projects-milestones")
router.register("projects/tasks", ProjectTaskViewSet, basename="projects-tasks")
router.register("projects/time-entries", TimeEntryViewSet, basename="projects-time-entries")
router.register("projects/expenses", ProjectExpenseViewSet, basename="projects-expenses")
router.register("projects/comments", ProjectCommentViewSet, basename="projects-comments")
