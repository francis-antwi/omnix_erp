"""Branch scoping helpers."""

from apps.core.tenancy import get_current_branch, get_current_company


def current_branch():
    return get_current_branch()


def _is_company_admin(user):
    """Return True for platform staff or company administrators."""
    if getattr(user, "is_superuser", False) or getattr(user, "is_staff", False):
        return True
    role = getattr(user, "role", None)
    return role is not None and getattr(role, "slug", None) in {"super-admin", "administrator"}


def user_branches(user):
    """Return branches a user may access."""
    if user is None:
        return []
    if _is_company_admin(user):
        from apps.company.models import Branch

        company = getattr(user, "company", None) or get_current_company()
        if company is not None:
            return list(Branch.all_objects.filter(company=company))
        return list(Branch.all_objects.all())
    branch = getattr(user, "branch", None)
    return [branch] if branch is not None else []


def user_can_access_branch(user, branch):
    if branch is None:
        return True
    if user is None:
        return False
    if _is_company_admin(user):
        company = getattr(user, "company", None) or get_current_company()
        if company is not None and getattr(branch, "company_id", None) != getattr(company, "pk", None):
            return False
        return True
    user_branch = getattr(user, "branch", None)
    if user_branch is None:
        # users without a branch are company-scoped
        company = getattr(user, "company", None)
        return company is not None and getattr(branch, "company_id", None) == getattr(company, "pk", None)
    return getattr(user_branch, "pk", None) == getattr(branch, "pk", None)


def scope_queryset(qs, branch=None, user=None, include_all=False):
    """Filter a queryset by branch when the model has a branch field."""
    model = getattr(qs, "model", None)
    if model is None:
        return qs
    try:
        model._meta.get_field("branch")
    except Exception:
        return qs
    if include_all:
        return qs
    if branch is None and user is not None and _is_company_admin(user):
        return qs
    if branch is None:
        if user is not None:
            branches = user_branches(user)
            if branches:
                return qs.filter(branch__in=branches)
            branch = getattr(user, "branch", None)
        if branch is None:
            branch = get_current_branch()
    if branch is None:
        return qs
    return qs.filter(branch=branch)


def branch_for_object(obj, branch=None):
    if branch is not None:
        return branch
    if getattr(obj, "branch", None) is not None:
        return obj.branch
    return get_current_branch()
