"""Forms for registration, login, 2FA, profile and team management."""

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError

from .models import User

UserModel = get_user_model()


class RegisterForm(forms.Form):
    """Self-service company registration."""

    first_name = forms.CharField(max_length=80, label="First name")
    last_name = forms.CharField(max_length=80, label="Last name")
    email = forms.EmailField(label="Work email")
    company_name = forms.CharField(max_length=150, label="Company name")
    plan = forms.ModelChoiceField(queryset=None, required=False, label="Plan", empty_label=None)
    cycle = forms.ChoiceField(choices=[("monthly", "Monthly"), ("quarterly", "Quarterly"), ("annual", "Annual")], required=False, label="Billing cycle")
    password1 = forms.CharField(widget=forms.PasswordInput, label="Password")
    password2 = forms.CharField(widget=forms.PasswordInput, label="Confirm password")
    terms = forms.BooleanField(label="I accept the terms of service")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from apps.billing.models import Plan

        Plan.ensure_defaults()
        self.fields["plan"].queryset = Plan.objects.filter(is_active=True).order_by("sort_order", "monthly_price", "name")
        if not self.is_bound:
            default = Plan.default()
            self.fields["plan"].initial = default.pk if default is not None else None
            self.fields["cycle"].initial = "monthly"

    def clean_plan(self):
        from apps.billing.models import Plan

        return self.cleaned_data.get("plan") or Plan.default()

    def clean_cycle(self):
        return self.cleaned_data.get("cycle") or "monthly"

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if UserModel.objects.filter(email__iexact=email).exists():
            raise ValidationError("An account with this email already exists.")
        return email

    def clean(self):
        cleaned = super().clean()
        password1 = cleaned.get("password1")
        password2 = cleaned.get("password2")
        if password1 and password2 and password1 != password2:
            self.add_error("password2", "The two passwords do not match.")
        if password1:
            try:
                validate_password(password1)
            except ValidationError as exc:
                self.add_error("password1", exc)
        return cleaned


class LoginForm(forms.Form):
    """Email/password login with optional Remember Me and CAPTCHA."""

    email = forms.EmailField(label="Email")
    password = forms.CharField(widget=forms.PasswordInput, label="Password")
    remember_me = forms.BooleanField(required=False, label="Remember me for 30 days")
    captcha_token = forms.CharField(required=False, widget=forms.HiddenInput)
    captcha_answer = forms.CharField(required=False, label="CAPTCHA answer")


class TwoFactorCodeForm(forms.Form):
    """6-digit TOTP code form."""

    code = forms.CharField(max_length=10, label="Authenticator code", widget=forms.TextInput(attrs={"autocomplete": "one-time-code", "inputmode": "numeric"}))


class TwoFactorPasswordForm(forms.Form):
    """Confirm password for disabling 2FA."""

    password = forms.CharField(widget=forms.PasswordInput, label="Current password")


class ProfileForm(forms.ModelForm):
    """Self-service profile form."""

    class Meta:
        model = User
        fields = ["first_name", "last_name", "phone", "theme", "timezone", "avatar", "email"]
        widgets = {"email": forms.EmailInput(attrs={"readonly": "readonly"})}


class TeamMemberForm(forms.ModelForm):
    """Administrator form to create or edit a user inside the active company."""

    accepts_request = True
    password = forms.CharField(
        required=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
        help_text="Leave empty to keep the current password. Required for new users.",
    )

    class Meta:
        model = User
        fields = ["email", "first_name", "last_name", "phone", "role", "branch", "is_active"]

    def __init__(self, *args, request=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.request = request
        self.fields["password"].required = self.instance.pk is None
        if request is not None and getattr(request, "company", None) is not None:
            self.fields["branch"].queryset = request.company.branch_set.all() if hasattr(request.company, "branch_set") else self.fields["branch"].queryset.none()
            from apps.company.models import Branch

            self.fields["branch"].queryset = Branch.all_objects.filter(company=request.company)
        from .models import Role

        self.fields["role"].queryset = Role.objects.all()
        self.fields["role"].required = True

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        qs = UserModel.objects.filter(email__iexact=email)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError("This email is already in use.")
        return email

    def clean_password(self):
        password = self.cleaned_data.get("password")
        if password:
            validate_password(password, user=self.instance)
        return password


class GooglePlanForm(forms.Form):
    """Plan and billing cycle choice for a new Google sign-in user."""

    plan = forms.ModelChoiceField(queryset=None, required=True, label="Plan", empty_label=None)
    cycle = forms.ChoiceField(choices=[("monthly", "Monthly"), ("quarterly", "Quarterly"), ("annual", "Annual")], required=True, label="Billing cycle")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from apps.billing.models import Plan

        Plan.ensure_defaults()
        self.fields["plan"].queryset = Plan.objects.filter(is_active=True).order_by("sort_order", "monthly_price", "name")
        if not self.is_bound:
            default = Plan.default()
            self.fields["plan"].initial = default.pk if default is not None else None
            self.fields["cycle"].initial = "monthly"


class TwoFactorLoginForm(TwoFactorCodeForm):
    """Form for the second login step."""

    remember_me = forms.BooleanField(required=False, label="Remember me for 30 days")
