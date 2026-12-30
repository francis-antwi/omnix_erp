"""REST API for site settings."""

from apps.core.api import TenantModelSerializer, TenantViewSet

from .models import SiteSetting


class SiteSettingSerializer(TenantModelSerializer):
    """Site setting serializer."""

    class Meta(TenantModelSerializer.Meta):
        model = SiteSetting


class SiteSettingViewSet(TenantViewSet):
    """Read and update branding settings for the active company."""

    model = SiteSetting
    serializer_class = SiteSettingSerializer
    http_method_names = ["get", "put", "patch", "head", "options"]
    action_permissions = {"update": "siteconfig.update", "partial_update": "siteconfig.update"}
    required_permission = "siteconfig.view"


from rest_framework.routers import DefaultRouter  # noqa: E402

router = DefaultRouter()
router.register("siteconfig/settings", SiteSettingViewSet, basename="siteconfig-settings")
