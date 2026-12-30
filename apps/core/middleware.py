"""Middlewares for tenant resolution and session idle timeout."""

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import logout
from django.http import HttpResponseRedirect
from django.urls import reverse
from django.utils import timezone

from apps.company.models import Branch, Company

from .tenancy import NO_COMPANY, get_current_company, reset_current_branch, reset_current_company, set_current_branch, set_current_company


class TenantMiddleware:
    """Resolve the active company for each request and bind it to the tenant context.

    Superusers see all companies unless they select one with the X-Company-ID
    header or an active_company_id session value. Regular users are always scoped
    to their own company; a user without a company sees no tenant data.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.company = None
        request.branch = None
        request.is_super_admin = False
        user = getattr(request, "user", None)
        context_company = None
        context_branch = None
        if user is not None and user.is_authenticated:
            if user.is_superuser:
                request.is_super_admin = True
                company_id = request.headers.get("X-Company-ID") or request.session.get("active_company_id")
                if company_id:
                    try:
                        company = Company.objects.filter(pk=int(company_id)).first()
                    except (TypeError, ValueError):
                        company = None
                    request.company = company
                    context_company = company
                branch_id = request.headers.get("X-Branch-ID") or request.session.get("active_branch_id")
                if branch_id:
                    try:
                        branch_qs = Branch.objects.all()
                        if request.company is not None:
                            branch_qs = branch_qs.filter(company=request.company)
                        request.branch = branch_qs.filter(pk=int(branch_id)).first()
                    except (TypeError, ValueError):
                        request.branch = None
                context_branch = request.branch
            else:
                request.company = getattr(user, "company", None)
                request.branch = getattr(user, "branch", None)
                context_company = request.company if request.company is not None else NO_COMPANY
                context_branch = request.branch
        token = set_current_company(context_company)
        branch_token = set_current_branch(context_branch)
        try:
            return self.get_response(request)
        finally:
            reset_current_company(token)
            reset_current_branch(branch_token)


class SessionTimeoutMiddleware:
    """Log out idle users after SESSION_IDLE_TIMEOUT seconds."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        path = request.path or ""
        skip = path.startswith(("/api/", "/healthz", "/static/", "/media/", "/accounts/logout"))
        if user is not None and user.is_authenticated and not skip:
            timeout = getattr(settings, "SESSION_IDLE_TIMEOUT", 3600)
            now = timezone.now().timestamp()
            last = request.session.get("last_activity")
            if last and now - float(last) > timeout:
                logout(request)
                messages.warning(request, "Your session expired due to inactivity. Please sign in again.")
                if path.startswith("/api/"):
                    return self.get_response(request)
                return HttpResponseRedirect(reverse("accounts:login") + f"?next={request.path}")
            if not last or now - float(last) > 30:
                request.session["last_activity"] = now
        return self.get_response(request)
