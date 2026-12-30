"""Template context processors for branding, navigation and notification counters."""


from .navigation import build_navigation


def branding(request):
    """Expose company branding, theme preference and site-level settings."""
    company = getattr(request, "company", None)
    site_setting = None
    if company is not None:
        try:
            from apps.siteconfig.models import SiteSetting

            site_setting = SiteSetting.objects.filter(company=company).first()
        except Exception:  # database may not be migrated yet
            site_setting = None
    theme = request.COOKIES.get("erp_theme", getattr(site_setting, "default_theme", "dark") if site_setting else "dark")
    if theme not in {"light", "dark"}:
        theme = "dark"
    return {
        "active_company": company,
        "site_setting": site_setting,
        "erp_theme": theme,
        "site_name": getattr(site_setting, "site_name", None) or (company.name if company else "Omnix"),
        "brand_color": getattr(site_setting, "primary_color", None) or "#4F46E5",
    }


def navigation(request):
    """Expose the sidebar navigation for authenticated users."""
    user = getattr(request, "user", None)
    if not (user and user.is_authenticated):
        return {"nav_sections": []}
    if request.path.startswith("/api/"):
        return {"nav_sections": []}
    try:
        allowed = None
        if not user.is_superuser:
            from apps.billing.services import allowed_apps_for_request

            allowed = allowed_apps_for_request(request)
        return {"nav_sections": build_navigation(user, getattr(request, "company", None), allowed)}
    except Exception:  # pragma: no cover - navigation must never break rendering
        return {"nav_sections": []}


def notifications(request):
    """Expose the unread in-app notification count."""
    user = getattr(request, "user", None)
    if not (user and user.is_authenticated) or request.path.startswith("/api/"):
        return {"unread_notifications": 0}
    try:
        from apps.notifications.models import Notification

        count = Notification.objects.filter(recipient=user, is_read=False).count()
    except Exception:  # pragma: no cover
        count = 0
    return {"unread_notifications": count}
