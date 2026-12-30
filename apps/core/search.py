"""Global search registry and execution.

Uses PostgreSQL full-text search when the database vendor is postgresql and
falls back to case-insensitive substring matching on SQLite/other databases.
"""

from django.db import connection
from django.db.models import Q
from django.urls import NoReverseMatch, reverse

_SEARCH_MODELS: list[dict] = []


def register_search(model, fields: list[str], label: str, url_name: str, app_label: str | None = None) -> None:
    """Register a model for global search."""
    if any(item["model"] is model for item in _SEARCH_MODELS):
        return
    _SEARCH_MODELS.append(
        {
            "model": model,
            "fields": fields,
            "label": label,
            "url_name": url_name,
            "app_label": app_label or model._meta.app_label,
        }
    )


def registered_searches() -> list[dict]:
    """Return all search registrations."""
    return list(_SEARCH_MODELS)


def search_model(entry: dict, query: str, company, limit: int = 5) -> list[dict]:
    """Run one model search and return serialized results with URLs."""
    model = entry["model"]
    manager = getattr(model, "all_objects", model.objects)
    qs = manager.all()
    if company is not None and any(f.name == "company" for f in model._meta.fields):
        qs = qs.filter(company=company)
    if connection.vendor == "postgresql":
        from django.contrib.postgres.search import SearchQuery, SearchVector

        vector = SearchVector(*entry["fields"])
        qs = qs.annotate(search=vector).filter(search=SearchQuery(query))
    else:
        condition = Q()
        for field in entry["fields"]:
            condition |= Q(**{f"{field}__icontains": query})
        qs = qs.filter(condition)
    results = []
    for obj in qs[:limit]:
        try:
            url = reverse(entry["url_name"], args=[obj.pk])
        except NoReverseMatch:
            url = ""
        results.append({"id": obj.pk, "label": str(obj), "url": url, "module": entry["label"]})
    return results


def global_search(query: str, company, limit_per_model: int = 5, user=None) -> list[dict]:
    """Search every registered model and return grouped results."""
    from .permissions import user_has_perm

    query = (query or "").strip()
    if len(query) < 2:
        return []
    groups = []
    for entry in _SEARCH_MODELS:
        if company is None and not entry.get("allow_no_company"):
            # Super admins without an active company get no tenant results.
            continue
        if user is not None and not user_has_perm(user, f"{entry['app_label']}.view"):
            continue
        if user is not None and not getattr(user, "is_superuser", False) and company is not None:
            from apps.billing.services import module_allowed

            if not module_allowed(company, entry["app_label"]):
                continue
        try:
            results = search_model(entry, query, company, limit_per_model)
        except Exception:  # pragma: no cover - a single bad model must not break search
            results = []
        if results:
            groups.append({"label": entry["label"], "results": results})
    return groups
