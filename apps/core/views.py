"""Core function views: health check, home redirect and global search."""

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.contrib.staticfiles import finders
from django.core.cache import cache
from django.db import connection
from django.http import FileResponse, Http404, HttpResponseRedirect, JsonResponse
from django.shortcuts import render
from django.urls import reverse
from django.core.exceptions import PermissionDenied
from django.views.decorators.cache import never_cache

from .search import global_search


@never_cache
def healthz(request):
    """Liveness/readiness probe used by Docker, Nginx and load balancers."""
    status = {"status": "ok", "database": "ok", "cache": "ok"}
    code = 200
    try:
        connection.ensure_connection()
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception as exc:  # pragma: no cover - failure path
        status["database"] = "error"
        status["status"] = "error"
        status["database_error"] = str(exc)[:200]
        code = 503
    try:
        cache.set("healthz", "ok", 10)
        if cache.get("healthz") != "ok":
            raise RuntimeError("cache readback failed")
    except Exception as exc:  # pragma: no cover - failure path
        status["cache"] = "error"
        status["status"] = "degraded"
        status["cache_error"] = str(exc)[:200]
    return JsonResponse(status, status=code)


@never_cache
def favicon(request):
    """Serve the site favicon for browsers that request /favicon.ico directly."""
    path = finders.find("img/favicon.ico")
    if not path:
        raise Http404("favicon not found")
    return FileResponse(open(path, "rb"), content_type="image/x-icon")


@login_required
def protected_media(request, path):
    """Serve uploaded media to signed-in users when no web server handles /media/."""
    from django.views.static import serve

    return serve(request, path, document_root=settings.MEDIA_ROOT)


def home(request):
    """Redirect to the dashboard for signed-in users, otherwise to login."""
    if request.user.is_authenticated:
        return HttpResponseRedirect(reverse("dashboard:home"))
    return HttpResponseRedirect(reverse("accounts:login"))


@login_required
def global_search_view(request):
    """HTML global search results page."""
    query = (request.GET.get("q") or "").strip()
    groups = global_search(query, request.company, user=request.user) if query else []
    return render(request, "core/search.html", {"query": query, "groups": groups})


@login_required
def module_hub(request, app_label):
    """Show the screens of one app as simple cards."""
    from .navigation import APP_META, app_cards, app_meta

    if app_label not in APP_META:
        raise Http404("App not found")
    company = getattr(request, "company", None)
    if not request.user.is_superuser:
        from apps.billing.services import module_allowed

        if not module_allowed(company, app_label):
            raise PermissionDenied("This module is not included in your company plan.")
    cards = app_cards(request.user, app_label)
    if not cards and not request.user.is_superuser:
        raise PermissionDenied("You do not have permission to see this app.")
    label, icon, description = app_meta(app_label)
    return render(
        request,
        "core/hub.html",
        {"app_label": app_label, "app_title": label, "app_icon": icon, "app_description": description, "cards": cards},
    )


@login_required
def search_suggest(request):
    """JSON suggestions endpoint used by the top search bar (HTMX/fetch)."""
    query = (request.GET.get("q") or "").strip()
    groups = global_search(query, request.company, limit_per_model=4, user=request.user) if query else []
    return JsonResponse({"query": query, "groups": groups})
