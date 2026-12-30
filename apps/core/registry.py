"""Module registry: each app declares its CRUD UI modules here for menus, URLs and search."""

from dataclasses import dataclass, field
from typing import Any, Callable


@dataclass
class Module:
    """Configuration for one generic CRUD screen (list/create/edit/delete/detail)."""

    app_label: str
    slug: str
    model: Any
    label: str
    icon: str = "bi-grid"
    fields: list[str] = field(default_factory=list)
    columns: list[tuple[str, str]] = field(default_factory=list)
    search_fields: list[str] = field(default_factory=list)
    filterset_fields: list[str] = field(default_factory=list)
    form_class: Any = None
    create_service: Callable | None = None
    update_service: Callable | None = None
    list_select_related: tuple[str, ...] = ()
    description: str = ""
    read_only: bool = False
    detail_view: Any = None
    list_view: Any = None
    import_url_name: str = ""

    @property
    def permission_prefix(self) -> str:
        return self.app_label

    @property
    def url_list_name(self) -> str:
        return f"{self.app_label}_{self.slug}_list"


AUDIT_FIELDS = {"id", "company", "created_by", "created_at", "updated_at"}


def module_fields(module: Module) -> list[str]:
    """Return the explicit form fields, or all editable scalar fields by default."""
    if module.fields:
        return list(module.fields)
    return [f.name for f in module.model._meta.fields if f.editable and f.name not in AUDIT_FIELDS]


def module_columns(module: Module) -> list[tuple[str, str]]:
    """Return explicit list columns, or the first six scalar fields by default."""
    if module.columns:
        return list(module.columns)
    return [(f.name, str(f.verbose_name).title()) for f in module.model._meta.fields if f.name not in AUDIT_FIELDS][:6]


_REGISTRY: list[Module] = []


def register_modules(modules: list[Module]) -> list[Module]:
    """Register UI modules from an app's web module."""
    _REGISTRY.extend(modules)
    return modules


def get_modules() -> list[Module]:
    """Return all registered modules."""
    return list(_REGISTRY)
