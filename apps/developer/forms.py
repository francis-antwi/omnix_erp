"""Forms for the developer dashboard: users, plans and subscriptions."""

from django import forms
from django.contrib.auth.password_validation import validate_password

from apps.accounts.models import Role, User
from apps.billing.models import CYCLE_CHOICES, PLAN_MODULE_CHOICES, Plan


class DeveloperUserForm(forms.ModelForm):
    """Create or edit any user of the platform."""

    password = forms.CharField(
        required=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
        label="Password",
        help_text="Required for a new user. Leave empty to keep the current password.",
    )

    class Meta:
        model = User
        fields = ["email", "first_name", "last_name", "phone", "company", "role", "is_active", "is_staff", "is_superuser"]

    def __init__(self, *args, request=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.request = request
        self.fields["company"].required = False
        self.fields["role"].queryset = Role.objects.order_by("name")
        self.fields["role"].required = False
        if self.instance.pk is None:
            self.fields["password"].required = True
        if request is not None and self.instance.pk and self.instance.pk == request.user.pk:
            self.fields["is_superuser"].disabled = True
            self.fields["is_active"].disabled = True

    def clean_email(self):
        email = (self.cleaned_data.get("email") or "").strip().lower()
        queryset = User.objects.filter(email__iexact=email)
        if self.instance.pk:
            queryset = queryset.exclude(pk=self.instance.pk)
        if queryset.exists():
            raise forms.ValidationError("This email address is already in use.")
        return email

    def clean_password(self):
        password = self.cleaned_data.get("password") or ""
        if password:
            validate_password(password, user=self.instance)
        elif not self.instance.pk:
            raise forms.ValidationError("Set a password for the new user.")
        return password

    def clean(self):
        cleaned = super().clean()
        if not cleaned.get("company") and not cleaned.get("is_superuser"):
            self.add_error("company", "Choose a company for this user.")
        if cleaned.get("is_superuser"):
            cleaned["is_staff"] = True
        return cleaned

    def save(self, commit=True):
        user = super().save(commit=False)
        password = self.cleaned_data.get("password")
        if password:
            user.set_password(password)
        if self.instance.pk is None:
            user.email_verified = True
        if commit:
            user.save()
            self.save_m2m()
        return user


class PlanForm(forms.ModelForm):
    """Create or edit a billing plan, its three cycle prices and its limits."""

    allowed_modules = forms.MultipleChoiceField(
        choices=PLAN_MODULE_CHOICES,
        required=False,
        widget=forms.CheckboxSelectMultiple,
        label="Allowed modules",
        help_text="Leave all unchecked to allow every module. Dashboard, team members, notifications and billing are always allowed.",
    )

    class Meta:
        model = Plan
        fields = ["name", "slug", "description", "monthly_price", "quarterly_price", "annual_price", "currency", "is_active", "is_default", "sort_order", "max_users", "allowed_modules"]
        widgets = {"description": forms.Textarea(attrs={"rows": 2})}
        help_texts = {"max_users": "Maximum active users of a company on this plan. Use 0 for no limit."}

    def clean_max_users(self):
        value = self.cleaned_data.get("max_users") or 0
        return value

    def clean_currency(self):
        return (self.cleaned_data.get("currency") or "USD").strip().upper()[:3]

    def clean_slug(self):
        slug = (self.cleaned_data.get("slug") or "").strip()
        if slug:
            queryset = Plan.objects.filter(slug=slug)
            if self.instance.pk:
                queryset = queryset.exclude(pk=self.instance.pk)
            if queryset.exists():
                raise forms.ValidationError("This slug is already used by another plan.")
        return slug


class SubscriptionForm(forms.Form):
    """Choose the plan and the billing cycle for a company."""

    plan = forms.ModelChoiceField(queryset=Plan.objects.none(), label="Plan")
    cycle = forms.ChoiceField(choices=CYCLE_CHOICES, label="Billing cycle")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        Plan.ensure_defaults()
        self.fields["plan"].queryset = Plan.objects.order_by("sort_order", "monthly_price", "name")
