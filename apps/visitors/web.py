"""Web URLs and module registry for visitors."""

from django.urls import path

from apps.core.crud import crud_urlpatterns
from apps.core.registry import Module, register_modules

from .models import Visit, Visitor
from .views import VisitDetailView, create_visit_from_form, visit_check_in, visit_check_out, visit_pass

app_name = "visitors"

VISIT_MODULE = Module(app_label="visitors", slug="visits", model=Visit, label="Visit", icon="bi-person-badge", detail_view=VisitDetailView, create_service=create_visit_from_form, columns=[("visitor", "Visitor"), ("host", "Host"), ("purpose", "Purpose"), ("scheduled_start", "Scheduled"), ("status", "Status")], search_fields=["visitor__full_name", "purpose"], description="Visitor visits and QR passes.")

MODULES = register_modules(
    [
        Module(app_label="visitors", slug="visitors", model=Visitor, label="Visitor", icon="bi-person-vcard", search_fields=["full_name", "email", "phone", "company_name"], description="Visitor register."),
        VISIT_MODULE,
    ]
)

urlpatterns = crud_urlpatterns(MODULES) + [
    path("visits/<int:pk>/check-in/", visit_check_in, name="visit_check_in"),
    path("visits/<int:pk>/check-out/", visit_check_out, name="visit_check_out"),
    path("pass/<uuid:pass_code>/", visit_pass, name="visit_pass"),
]
