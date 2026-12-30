"""Web views for company profile."""

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.urls import reverse_lazy
from django.views.generic import UpdateView

from apps.core.crud import style_form
from apps.core.permissions import RolePermissionMixin

from .forms import CompanyProfileForm
from .models import Company


class CompanyProfileView(LoginRequiredMixin, RolePermissionMixin, UpdateView):
    """Edit the active company profile and branding."""

    model = Company
    form_class = CompanyProfileForm
    template_name = "company/profile.html"
    success_url = reverse_lazy("company_profile")

    def get_required_permission(self):
        return "company.update"

    def get_object(self, queryset=None):
        if self.request.company is None:
            from django.core.exceptions import PermissionDenied

            raise PermissionDenied("No active company.")
        return self.request.company

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        style_form(form)
        return form

    def form_valid(self, form):
        messages.success(self.request, "Company profile updated.")
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["module"] = {"label": "Company Profile", "app_label": "company", "slug": "profile"}
        return context
