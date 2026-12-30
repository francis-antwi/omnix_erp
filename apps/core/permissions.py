"""Role based access control: default role permissions, DRF permission and web mixin.

Permission codenames use the form ``<app_label>.<action>`` where action is one of
view, create, update, delete. The wildcard ``*`` grants everything; ``<app>.*``
grants every action inside an app.
"""

from functools import wraps

from django.core.exceptions import PermissionDenied
from rest_framework.permissions import BasePermission

MODULE_APPS = [
    "accounts", "dashboard", "company", "hr", "payroll", "customers", "crm", "suppliers", "warehouse",
    "inventory", "procurement", "accounting", "finance", "sales", "pos", "projects", "helpdesk",
    "assets", "fleet", "visitors", "documents", "messaging", "notifications", "calendar",
    "reports", "analytics", "siteconfig", "audit", "integrations",
]
VIEW_ONLY = {f"{app}.view" for app in MODULE_APPS}

DEFAULT_ROLE_PERMISSIONS = {
    "super-admin": ["*"],
    "administrator": ["*"],
    "hr-manager": [
        "dashboard.view", "hr.*", "payroll.view", "payroll.create", "payroll.update",
        "calendar.*", "visitors.*", "documents.*", "notifications.*", "messaging.*",
        "reports.view", "reports.create", "projects.view", "helpdesk.view", "analytics.view",
    ],
    "accountant": [
        "dashboard.view", "accounting.*", "finance.*", "payroll.view", "payroll.update",
        "sales.view", "procurement.view", "customers.view", "suppliers.view", "reports.*",
        "analytics.view", "documents.view", "notifications.*", "messaging.*", "audit.view",
    ],
    "sales-manager": [
        "dashboard.view", "crm.*", "customers.*", "sales.*", "pos.*", "inventory.view",
        "warehouse.view", "reports.view", "reports.create", "analytics.view", "calendar.*",
        "notifications.*", "messaging.*", "documents.view", "helpdesk.view",
    ],
    "procurement-officer": [
        "dashboard.view", "procurement.*", "suppliers.*", "inventory.view", "warehouse.view",
        "accounting.view", "finance.view", "reports.view", "reports.create", "notifications.*",
        "messaging.*", "documents.view", "calendar.view",
    ],
    "inventory-manager": [
        "dashboard.view", "inventory.*", "warehouse.*", "suppliers.view", "procurement.view",
        "sales.view", "reports.*", "analytics.view", "notifications.*", "messaging.*",
        "documents.view", "calendar.view",
    ],
    "warehouse-manager": [
        "dashboard.view", "warehouse.*", "inventory.*", "procurement.view", "sales.view",
        "reports.view", "reports.create", "notifications.*", "messaging.*", "documents.view",
        "calendar.view",
    ],
    "marketing-manager": [
        "dashboard.view", "crm.*", "customers.*", "sales.view", "reports.view", "analytics.*",
        "calendar.*", "notifications.*", "messaging.*", "documents.view",
    ],
    "branch-manager": [
        "dashboard.view", "company.view", "hr.view", "hr.create", "hr.update", "sales.*",
        "crm.*", "customers.*", "inventory.view", "warehouse.view", "procurement.view",
        "finance.view", "accounting.view", "reports.*", "analytics.view", "projects.*",
        "helpdesk.*", "assets.view", "fleet.*", "visitors.*", "calendar.*", "notifications.*",
        "messaging.*", "documents.*", "audit.view",
    ],
    "employee": [
        "dashboard.view", "hr.view", "calendar.view", "calendar.create", "helpdesk.view",
        "helpdesk.create", "helpdesk.update", "projects.view", "projects.update",
        "messaging.*", "documents.view", "notifications.*", "reports.view",
    ],
    "customer-support": [
        "dashboard.view", "helpdesk.*", "crm.view", "customers.view", "sales.view",
        "messaging.*", "notifications.*", "documents.view", "calendar.view", "reports.view",
    ],
    "auditor": sorted(VIEW_ONLY | {"audit.view", "reports.create", "analytics.view", "notifications.*", "messaging.*"}),
    "read-only-user": sorted(f"{app}.view" for app in MODULE_APPS if app not in {"messaging", "notifications"}) + ["notifications.*", "messaging.view"],
}

ROLE_NAMES = {
    "super-admin": "Super Admin",
    "administrator": "Administrator",
    "hr-manager": "HR Manager",
    "accountant": "Accountant",
    "sales-manager": "Sales Manager",
    "procurement-officer": "Procurement Officer",
    "inventory-manager": "Inventory Manager",
    "warehouse-manager": "Warehouse Manager",
    "marketing-manager": "Marketing Manager",
    "branch-manager": "Branch Manager",
    "employee": "Employee",
    "customer-support": "Customer Support",
    "auditor": "Auditor",
    "read-only-user": "Read Only User",
}

DRF_ACTION_MAP = {
    "list": "view",
    "retrieve": "view",
    "create": "create",
    "update": "update",
    "partial_update": "update",
    "destroy": "delete",
}


def user_has_perm(user, perm: str) -> bool:
    """Return True when the user is allowed the given permission codename."""
    if not getattr(user, "is_authenticated", False):
        return False
    if user.is_superuser or user.is_staff:
        return True
    role = getattr(user, "role", None)
    if role is None:
        return False
    if role.slug == "super-admin":
        return True
    perms = set(role.permissions or [])
    if "*" in perms:
        return True
    app_label = perm.split(".", 1)[0]
    return perm in perms or f"{app_label}.*" in perms


def user_permissions(user) -> list[str]:
    """Return the configured permission list for display purposes."""
    if getattr(user, "is_superuser", False):
        return ["*"]
    role = getattr(user, "role", None)
    return list(role.permissions or []) if role else []


class RolePermission(BasePermission):
    """DRF permission that checks Role permissions for the view's model action."""

    message = "You do not have permission to perform this action."

    def has_permission(self, request, view):
        user = request.user
        if not (user and user.is_authenticated):
            return False
        if user.is_superuser or user.is_staff:
            return True
        perms = getattr(view, "action_permissions", {}) or {}
        action = getattr(view, "action", None)
        perm = getattr(view, "required_permission", None) or perms.get(action)
        if not perm:
            model = getattr(view, "model", None) or getattr(getattr(view, "queryset", None), "model", None)
            if model is None:
                return True
            app_label = model._meta.app_label
            verb = DRF_ACTION_MAP.get(action, "view")
            perm = f"{app_label}.{verb}"
        return user_has_perm(user, perm)


class RolePermissionMixin:
    """Class-based-view mixin that enforces a required permission on dispatch."""

    permission_action = "view"
    required_permission: str | None = None

    def get_required_permission(self) -> str | None:
        if self.required_permission:
            return self.required_permission
        return None

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            from django.contrib.auth.views import redirect_to_login

            return redirect_to_login(request.get_full_path())
        perm = self.get_required_permission()
        if perm and not user_has_perm(request.user, perm):
            raise PermissionDenied("You do not have permission to access this page.")
        return super().dispatch(request, *args, **kwargs)


def require_perm(perm: str):
    """Decorator for function views that checks a permission codename."""

    def decorator(view_func):
        @wraps(view_func)
        def wrapper(request, *args, **kwargs):
            if not request.user.is_authenticated:
                from django.contrib.auth.views import redirect_to_login

                return redirect_to_login(request.get_full_path())
            if not user_has_perm(request.user, perm):
                raise PermissionDenied("You do not have permission to access this page.")
            return view_func(request, *args, **kwargs)

        wrapper.required_permission = perm
        return wrapper

    return decorator
