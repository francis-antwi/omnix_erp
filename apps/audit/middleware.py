"""Middleware that writes an ActivityLog row for authenticated mutating web requests."""

from .services import log_activity


class AuditLogMiddleware:
    """Log non-safe authenticated requests (web UI); API viewsets log their own actions."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        try:
            user = getattr(request, "user", None)
            path = request.path or ""
            if (
                user is not None
                and user.is_authenticated
                and request.method in {"POST", "PUT", "PATCH", "DELETE"}
                and not path.startswith(("/api/", "/static/", "/media/", "/admin/"))
                and response.status_code < 400
            ):
                action = {"POST": "create", "PUT": "update", "PATCH": "update", "DELETE": "delete"}.get(request.method, "other")
                if path.endswith("/delete/"):
                    action = "delete"
                log_activity(user, getattr(request, "company", None), action, request=request, status_code=response.status_code)
        except Exception:  # pragma: no cover
            pass
        return response
