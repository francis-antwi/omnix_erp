"""Forms for company settings."""

from django import forms

from .models import Company


class CompanyProfileForm(forms.ModelForm):
    """Edit company profile and branding."""

    class Meta:
        model = Company
        fields = (
            "name", "legal_name", "email", "phone", "website", "address", "city", "state",
            "country", "currency", "tax_id", "logo", "primary_color", "fiscal_year_start_month",
            "allow_negative_stock",
        )
        widgets = {"address": forms.Textarea(attrs={"rows": 2})}
