"""Generic, permission-aware CRUD views and URL builder used by every module screen."""

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import ValidationError
from django.db.models import ProtectedError, Q
from django.forms import Select, Textarea, modelform_factory
from django.http import HttpResponseRedirect
from django.urls import reverse
from django.views.generic import CreateView, DeleteView, DetailView, ListView, UpdateView

from . import importer
from .exceptions import ERPError
from .models import TenantModel
from .permissions import RolePermissionMixin
from .registry import Module, module_columns, module_fields


_RELATED_FIELDS_CACHE = {}


def _list_related_fields(module) -> list[str]:
    """Return select_related names for a module's list columns, computed once per module."""
    cached = _RELATED_FIELDS_CACHE.get(id(module))
    if cached is not None and cached[0] is module:
        return cached[1]
    related = list(module.list_select_related)
    for name, _label in module_columns(module):
        if name in related:
            continue
        try:
            field = module.model._meta.get_field(name)
        except Exception:
            continue
        if field.is_relation and (field.many_to_one or field.one_to_one):
            related.append(name)
    _RELATED_FIELDS_CACHE[id(module)] = (module, related)
    return related


def style_form(form) -> None:
    """Apply Bootstrap classes to all widgets of a bound form."""
    for name, field in form.fields.items():
        widget = field.widget
        existing = widget.attrs.get("class", "")
        input_type = getattr(widget, "input_type", "")
        if isinstance(widget, Textarea) and str(widget.attrs.get("rows", "10")) == "10":
            widget.attrs["rows"] = 3
        if input_type in {"checkbox", "radio"}:
            css = "form-check-input"
        elif input_type == "file":
            css = "form-control"
        else:
            css = "form-select" if isinstance(widget, Select) else "form-control"
        widget.attrs["class"] = f"{existing} {css}".strip()
        if field.required and input_type not in {"checkbox", "file", "hidden"}:
            widget.attrs.setdefault("required", "required")


def scope_form_querysets(form, company) -> None:
    """Restrict every relation field of a form to the active company (tenant isolation)."""
    if company is None:
        return
    for field in form.fields.values():
        queryset = getattr(field, "queryset", None)
        if queryset is None:
            continue
        model = getattr(queryset, "model", None)
        if model is None:
            continue
        if any(f.name == "company" for f in model._meta.fields):
            field.queryset = queryset.filter(company=company)


def apply_model_defaults(form, model) -> None:
    """Pre-fill unbound form fields with the model field defaults (so users see sensible values)."""
    if form.is_bound:
        return
    for name, form_field in form.fields.items():
        try:
            model_field = model._meta.get_field(name)
        except Exception:
            continue
        if form_field.initial not in (None, "") or not getattr(model_field, "has_default", lambda: False)():
            continue
        try:
            default = model_field.get_default()
        except Exception:
            continue
        if default is not None:
            form_field.initial = default


class ModuleAccessMixin(LoginRequiredMixin, RolePermissionMixin):
    """Common module access, permission and queryset logic."""

    module: Module = None
    action = "view"

    def get_required_permission(self):
        return f"{self.module.permission_prefix}.{self.action}"

    def get_queryset(self):
        if self.module is None:
            return super().get_queryset()
        qs = self.module.model.objects.all()
        related = _list_related_fields(self.module)
        if related:
            qs = qs.select_related(*related)
        query = (self.request.GET.get("q") or "").strip()
        if query and self.module.search_fields:
            condition = Q()
            for field in self.module.search_fields:
                condition |= Q(**{f"{field}__icontains": query})
            qs = qs.filter(condition)
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["module"] = self.module
        context["search_query"] = (self.request.GET.get("q") or "").strip()
        return context


class ModuleListView(ModuleAccessMixin, ListView):
    """Paginated, searchable list of a module's records."""

    template_name = "core/list.html"
    context_object_name = "objects"
    paginate_by = 20
    action = "view"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["columns"] = module_columns(self.module)
        context["total_count"] = context["paginator"].count if context.get("paginator") is not None else len(context["objects"])
        context["module_label"] = self.module.label
        context["import_url"] = importer.import_url_for(self.module)
        return context


class ModuleDetailView(ModuleAccessMixin, DetailView):
    """Read-only detail page that renders every model field."""

    template_name = "core/detail.html"
    context_object_name = "object"
    action = "view"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        obj = self.object
        rows = []
        for field in obj._meta.concrete_fields:
            if field.name in {"company", "created_by"}:
                continue
            rows.append({"name": field.name, "label": str(field.verbose_name).title()})
        court = [f for f in obj._meta.many_to_many]
        for field in court:
            rows.append({"name": field.name, "label": str(field.verbose_name).title()})
        context["detail_fields"] = rows
        return context


class ModuleFormMixin(ModuleAccessMixin):
    """Shared create/update form handling with tenant stamping and service hooks."""

    template_name = "core/form.html"

    def get_form_class(self):
        if self.module.form_class is not None:
            return self.module.form_class
        return modelform_factory(self.module.model, fields=module_fields(self.module))

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        if self.module.form_class is not None and getattr(self.module.form_class, "accepts_request", False):
            kwargs["request"] = self.request
        return kwargs

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        style_form(form)
        scope_form_querysets(form, getattr(self.request, "company", None))
        if self.module.form_class is None:
            apply_model_defaults(form, self.module.model)
        return form

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["module"] = self.module
        context["is_create"] = self.object is None
        return context

    def form_valid(self, form):
        service = self.module.create_service if self.object is None else self.module.update_service
        try:
            if service is not None:
                self.object = service(form, self.request)
            else:
                obj = form.save(commit=False)
                if self.object is None:
                    if isinstance(obj, TenantModel):
                        if self.request.company is None:
                            form.add_error(None, "No active company. Select a company before creating records.")
                            return self.form_invalid(form)
                        obj.company = self.request.company
                        obj.created_by = self.request.user if self.request.user.is_authenticated else None
                obj.save()
                form.save_m2m()
                self.object = obj
        except (ERPError, ValidationError) as exc:
            message = exc.messages if isinstance(exc, ValidationError) else str(exc)
            if isinstance(message, list):
                for item in message:
                    form.add_error(None, item)
            else:
                form.add_error(None, message)
            return self.form_invalid(form)
        messages.success(self.request, f"{self.module.label} saved successfully.")
        return HttpResponseRedirect(self.get_success_url())

    def get_success_url(self):
        return reverse(f"{self.module.app_label}_{self.module.slug}_detail", args=[self.object.pk])


class ModuleCreateView(ModuleFormMixin, CreateView):
    """Create a record for a module."""

    action = "create"
    object = None

    def get_queryset(self):
        return self.module.model.objects.none()


class ModuleUpdateView(ModuleFormMixin, UpdateView):
    """Edit an existing record."""

    action = "update"
    context_object_name = "object"


class ModuleDeleteView(ModuleAccessMixin, DeleteView):
    """Confirm and delete a record (POST performs the delete)."""

    template_name = "core/confirm_delete.html"
    context_object_name = "object"
    action = "delete"

    def form_valid(self, form):
        label = self.module.label
        success_url = reverse(f"{self.module.app_label}_{self.module.slug}_list")
        try:
            self.object.delete()
            messages.success(self.request, f"{label} deleted.")
        except ProtectedError:
            messages.error(self.request, f"{label} cannot be deleted because other records depend on it.")
        return HttpResponseRedirect(success_url)


def crud_urlpatterns(modules: list[Module]):
    """Build URL patterns for a list of registered modules."""
    from django.urls import path

    patterns = []
    for module in modules:
        prefix = f"{module.slug}/"
        detail_view = module.detail_view or ModuleDetailView
        list_view = module.list_view or ModuleListView
        patterns.append(path(prefix, list_view.as_view(module=module), name=f"{module.app_label}_{module.slug}_list"))
        patterns.append(path(f"{prefix}<int:pk>/", detail_view.as_view(module=module), name=f"{module.app_label}_{module.slug}_detail"))
        if not module.read_only:
            patterns += [
                path(f"{prefix}new/", ModuleCreateView.as_view(module=module), name=f"{module.app_label}_{module.slug}_create"),
                path(f"{prefix}<int:pk>/edit/", ModuleUpdateView.as_view(module=module), name=f"{module.app_label}_{module.slug}_update"),
                path(f"{prefix}<int:pk>/delete/", ModuleDeleteView.as_view(module=module), name=f"{module.app_label}_{module.slug}_delete"),
            ]
        if not module.import_url_name and importer.import_supported(module):
            patterns.append(
                path(f"{prefix}import/", importer.module_import_view, {"module": module}, name=f"{module.app_label}_{module.slug}_import")
            )
    return patterns
