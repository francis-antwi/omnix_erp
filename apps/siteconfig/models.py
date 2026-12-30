"""Per-company site settings: branding and feature switches."""

from django.core.validators import RegexValidator
from django.db import models

from apps.core.models import TenantModel


class SiteSetting(TenantModel):
    """One settings row per company (branding, locale and feature switches)."""

    company = models.OneToOneField("company.Company", on_delete=models.CASCADE, related_name="site_setting", editable=False)
    site_name = models.CharField(max_length=150, blank=True)
    tagline = models.CharField(max_length=200, blank=True)
    logo = models.ImageField(upload_to="branding/", blank=True, null=True)
    favicon = models.ImageField(upload_to="branding/", blank=True, null=True)
    primary_color = models.CharField(max_length=7, default="#01BED5", validators=[RegexValidator(r"^#[0-9A-Fa-f]{6}$", "Use a hex colour like #01BED5.")])
    accent_color = models.CharField(max_length=7, default="#0D213D", validators=[RegexValidator(r"^#[0-9A-Fa-f]{6}$", "Use a hex colour like #0D213D.")])
    default_theme = models.CharField(max_length=10, choices=[("light", "Light"), ("dark", "Dark")], default="dark")
    footer_text = models.CharField(max_length=200, blank=True)
    date_format = models.CharField(max_length=20, default="Y-m-d")
    enable_registration = models.BooleanField(default=True)
    enable_ai = models.BooleanField(default=True)
    enable_sms = models.BooleanField(default=False)
    enable_whatsapp = models.BooleanField(default=False)
    enable_push = models.BooleanField(default=True)

    class Meta(TenantModel.Meta):
        verbose_name = "Site setting"
        verbose_name_plural = "Site settings"

    def __str__(self):
        return f"Settings for {self.company}"
