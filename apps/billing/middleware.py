"""Billing access middleware: block company users when the subscription is not usable."""

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import HttpResponseRedirect, JsonResponse
from django.urls import reverse

from .models import PLAN_MODULE_KEYS

ALLOWED_PREFIXES = (
    "/billing/",
    "/accounts/logout",
    "/accounts/login",
    "/accounts/profile",
    "/static/",
    "/media/",
    "/healthz",
    "/api/",
    "/admin/",
    "/developer/",
)


class BillingAccessMiddleware:
    """Send signed-in users of an unpaid or expired company to the billing page."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user is None or not user.is_authenticated or user.is_superuser:
            return self.get_response(request)
        company = getattr(request, "company", None)
        if company is None:
            return self.get_response(request)
        from . import services as billing_services

        subscription = billing_services.subscription_for_request(request)
        if subscription is None:
            return self.get_response(request)
        # Active auto-renew subscriptions renew as soon as their period ends.

        billing_services.run_auto_renewals_for_subscription(subscription)
        if subscription.is_usable:
            return self.get_response(request)
        path = request.path or ""
        if path.startswith(ALLOWED_PREFIXES):
            if path.startswith("/api/") and not path.startswith("/api/v1/auth/"):
                return JsonResponse({"detail": "Your company subscription is not active. Contact the platform administrator."}, status=402)
            return self.get_response(request)
        messages.warning(request, "Your company subscription is not active. Choose a plan or contact the platform administrator.")
        return HttpResponseRedirect(reverse("billing:overview"))


MODULE_PATHS = set(PLAN_MODULE_KEYS)


def module_app_for_path(path: str) -> str:
    """Return the module app label from a web or API path."""
    parts = [part for part in (path or "").split("/") if part]
    if not parts:
        return ""
    if parts[0] == "api":
        if len(parts) >= 3 and parts[1] == "v1":
            return parts[2]
        return ""
    return parts[0]


class PlanAccessMiddleware:
    """Block company users from modules that their plan does not include."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user is None or not user.is_authenticated or user.is_superuser:
            return self.get_response(request)
        company = getattr(request, "company", None)
        if company is None:
            return self.get_response(request)
        path = request.path or ""
        app_label = module_app_for_path(path)
        if app_label not in MODULE_PATHS:
            return self.get_response(request)
        from . import services as billing_services

        subscription = billing_services.subscription_for_request(request)
        if subscription is None or not subscription.is_usable:
            return self.get_response(request)
        if subscription.plan.allows_app(app_label):
            return self.get_response(request)
        if path.startswith("/api/"):
            return JsonResponse({"detail": "This module is not included in your company plan."}, status=403)
        raise PermissionDenied("This module is not included in your company plan.")
