"""Template filters and tags for the ERP templates."""

from datetime import date, datetime
from decimal import Decimal

from django import template
from django.core.exceptions import FieldDoesNotExist
from django.utils.safestring import mark_safe

from apps.core.permissions import user_has_perm

register = template.Library()


@register.filter
def field_value(obj, name):
    """Resolve an attribute path (dotted allowed) on an object."""
    value = obj
    for part in str(name).split("."):
        if value is None:
            return ""
        value = getattr(value, part, None)
        if callable(value):
            try:
                value = value()
            except TypeError:
                value = ""
    return "" if value is None else value


@register.filter
def display_value(obj, name):
    """Render a model field value in a human friendly way."""
    if obj is None:
        return ""
    if name == "pk":
        return obj.pk
    try:
        field = obj._meta.get_field(name)
    except (FieldDoesNotExist, AttributeError):
        value = field_value(obj, name)
        if isinstance(value, Decimal):
            return f"{value:,.2f}"
        return value
    if getattr(field, "many_to_many", False):
        try:
            names = [str(item) for item in getattr(obj, name).all()]
        except Exception:
            names = []
        return ", ".join(names) if names else mark_safe('<span class="text-muted">—</span>')
    value = getattr(obj, name, None)
    if value is None or value == "":
        return mark_safe('<span class="text-muted">—</span>')
    if getattr(field, "choices", None):
        getter = getattr(obj, f"get_{name}_display", None)
        if getter:
            return getter()
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M")
    if isinstance(value, date):
        return value.strftime("%Y-%m-%d")
    if isinstance(value, Decimal):
        return f"{value:,.2f}"
    if field.is_relation:
        return str(value)
    return value


@register.simple_tag
def can(user, perm):
    """Return True if the user has the permission codename."""
    return user_has_perm(user, perm)


@register.filter
def has_perm(user, perm):
    """Template filter: {{ user|has_perm:"sales.create" }}."""
    return user_has_perm(user, perm)


@register.filter
def get_item(mapping, key):
    """Look up a key in a dict (for template loops)."""
    if isinstance(mapping, dict):
        return mapping.get(key)
    return None


@register.filter
def enum_label(value):
    """Turn an enum-style code such as 'linear_regression' into 'Linear regression'."""
    return str(value or "").replace("_", " ").strip().capitalize()


@register.filter
def pct(value, total):
    """Return value as a percentage of total, rounded to one decimal."""
    try:
        total = float(total)
        return round(float(value) / total * 100, 1) if total else 0
    except (TypeError, ValueError):
        return 0


@register.filter
def currency(value, symbol="$"):
    """Format a number as an amount with a currency symbol."""
    try:
        return f"{symbol}{float(value or 0):,.2f}"
    except (TypeError, ValueError):
        return f"{symbol}0.00"


@register.filter
def status_badge(value):
    """Map common status values to Bootstrap badge colours."""
    text = str(value or "").lower()
    if text in {"paid", "active", "completed", "approved", "closed", "present", "won", "resolved", "delivered", "received", "ok", "done"}:
        css = "success"
    elif text in {"pending", "draft", "open", "new", "in_progress", "processing", "scheduled", "partial", "partial_paid", "in progress"}:
        css = "warning"
    elif text in {"cancelled", "canceled", "rejected", "overdue", "lost", "failed", "absent", "critical", "error", "inactive", "terminated"}:
        css = "danger"
    elif text in {"sent", "confirmed", "posted", "shipped", "in_transit", "issued", "on_hold"}:
        css = "info"
    else:
        css = "secondary"
    return mark_safe(f'<span class="badge text-bg-{css}">{value if value not in (None, "") else "—"}</span>')


@register.filter
def allows_module(company, app_label):
    """Return True when the company plan includes the given module app."""
    from apps.billing.services import module_allowed
    return module_allowed(company, app_label)
