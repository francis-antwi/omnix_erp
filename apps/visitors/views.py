"""Visitor web views: visit detail/QR pass and check-in/out actions."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect

from apps.core.crud import ModuleDetailView
from apps.core.exceptions import ERPError
from apps.core.permissions import require_perm

from . import services
from .models import Visit


class VisitDetailView(ModuleDetailView):
    """Visit detail with QR pass and check-in/out controls."""

    template_name = "visitors/visit_detail.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["qr_code"] = services.visit_qr_data_uri(self.object)
        return context


@login_required
@require_perm("visitors.update")
def visit_check_in(request, pk):
    """Check a visitor in."""
    visit = get_object_or_404(Visit, pk=pk)
    try:
        services.check_in_visit(visit, request.user)
        messages.success(request, f"{visit.visitor.full_name} checked in.")
    except ERPError as exc:
        messages.error(request, str(exc))
    return redirect("visitors_visits_detail", pk=visit.pk)


@login_required
@require_perm("visitors.update")
def visit_check_out(request, pk):
    """Check a visitor out."""
    visit = get_object_or_404(Visit, pk=pk)
    try:
        services.check_out_visit(visit, request.user)
        messages.success(request, f"{visit.visitor.full_name} checked out.")
    except ERPError as exc:
        messages.error(request, str(exc))
    return redirect("visitors_visits_detail", pk=visit.pk)


@login_required
@require_perm("visitors.view")
def visit_pass(request, pass_code):
    """Printable QR pass for a visit."""
    visit = get_object_or_404(Visit, pass_code=pass_code)
    return VisitDetailView.as_view(module=_visit_module(), template_name="visitors/pass.html")(request, pk=visit.pk)


def create_visit_from_form(form, request):
    """Create a visit through the service so the pass code and host notification run."""
    data = form.cleaned_data
    return services.register_visit(
        request.company,
        data["visitor"],
        data.get("purpose") or "",
        host=data.get("host"),
        scheduled_start=data.get("scheduled_start"),
        scheduled_end=data.get("scheduled_end"),
        user=request.user if request.user.is_authenticated else None,
        notes=data.get("notes") or "",
    )


def _visit_module():
    from .web import VISIT_MODULE

    return VISIT_MODULE
