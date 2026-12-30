"""Company, branch and fiscal year models. Company is the tenant root."""

from datetime import date

from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.utils.text import slugify

from apps.core.models import TenantModel, TimeStampedModel


class Company(TimeStampedModel):
    """Tenant root record. Every tenant-scoped row references one company."""

    name = models.CharField(max_length=150)
    slug = models.SlugField(max_length=170, unique=True, blank=True)
    legal_name = models.CharField(max_length=200, blank=True)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=30, blank=True)
    website = models.URLField(blank=True)
    address = models.TextField(blank=True)
    city = models.CharField(max_length=100, blank=True)
    state = models.CharField(max_length=100, blank=True)
    country = models.CharField(max_length=100, blank=True)
    currency = models.CharField(max_length=3, default="USD")
    tax_id = models.CharField(max_length=50, blank=True)
    logo = models.ImageField(upload_to="logos/", blank=True, null=True)
    primary_color = models.CharField(
        max_length=7,
        default="#01BED5",
        validators=[RegexValidator(r"^#[0-9A-Fa-f]{6}$", "Use a hex colour like #2563eb.")],
    )
    fiscal_year_start_month = models.PositiveSmallIntegerField(default=1, validators=[MinValueValidator(1), MaxValueValidator(12)])
    allow_negative_stock = models.BooleanField(
        default=False,
        help_text="Allow stock adjustments and issues to make stock negative.",
    )
    is_active = models.BooleanField(default=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "companies"

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.name)[:160] or "company"
            slug = base
            counter = 1
            while Company.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                counter += 1
                slug = f"{base}-{counter}"
            self.slug = slug
        self.currency = (self.currency or "USD").upper()
        super().save(*args, **kwargs)


class Branch(TenantModel):
    """Office branch belonging to a company."""

    name = models.CharField(max_length=150)
    code = models.CharField(max_length=30)
    address = models.TextField(blank=True)
    city = models.CharField(max_length=100, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)
    manager_name = models.CharField(max_length=150, blank=True)
    is_head_office = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    class Meta(TenantModel.Meta):
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["company", "code"], name="uniq_branch_code_per_company")]

    def __str__(self):
        return f"{self.name} ({self.code})"


class FiscalYear(TenantModel):
    """Accounting fiscal year for a company."""

    name = models.CharField(max_length=60)
    start_date = models.DateField()
    end_date = models.DateField()
    is_closed = models.BooleanField(default=False)

    class Meta(TenantModel.Meta):
        ordering = ["-start_date"]
        constraints = [models.UniqueConstraint(fields=["company", "name"], name="uniq_fiscal_year_per_company")]

    def __str__(self):
        return self.name

    def clean(self):
        from django.core.exceptions import ValidationError

        if self.start_date and self.end_date and self.end_date <= self.start_date:
            raise ValidationError({"end_date": "End date must be after start date."})

    @classmethod
    def current(cls, company=None):
        """Return the open fiscal year that contains today for the company."""
        today = date.today()
        qs = cls.objects.filter(start_date__lte=today, end_date__gte=today)
        if company is not None:
            qs = qs.for_company(company)
        return qs.order_by("-start_date").first()
