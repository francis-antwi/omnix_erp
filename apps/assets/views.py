"""Asset web views: asset detail with history and maintenance."""

from apps.core.crud import ModuleDetailView


class AssetDetailView(ModuleDetailView):
    """Asset detail with assignments, maintenance and lifecycle history."""

    template_name = "assets/asset_detail.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["assignments"] = self.object.assignments.select_related("employee")
        context["maintenance_records"] = self.object.maintenance_records.all()
        context["history"] = self.object.history.select_related("performed_by")[:30]
        return context
