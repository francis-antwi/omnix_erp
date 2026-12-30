"""Billing models: plans, company subscriptions and subscription invoices."""

from calendar import monthrange
from datetime import date
from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone
from django.utils.text import slugify

from apps.core.models import TimeStampedModel
from apps.core.utils import next_number

CYCLE_MONTHS = {"monthly": 1, "quarterly": 3, "annual": 12}
CYCLE_CHOICES = [("monthly", "Monthly"), ("quarterly", "Quarterly"), ("annual", "Annual")]

# Modules every plan includes: home, own team and account, notifications and billing.
PLAN_CORE_APPS = {"dashboard", "accounts", "notifications"}
# Business modules a plan can allow or block.
PLAN_MODULE_LABELS = [
    ("sales", "Sales"),
    ("pos", "Point of sale"),
    ("customers", "Customers"),
    ("crm", "CRM"),
    ("suppliers", "Suppliers"),
    ("procurement", "Procurement"),
    ("warehouse", "Warehouse"),
    ("inventory", "Inventory"),
    ("accounting", "Accounting"),
    ("finance", "Finance"),
    ("payroll", "Payroll"),
    ("hr", "HR"),
    ("projects", "Projects"),
    ("helpdesk", "Helpdesk"),
    ("calendar", "Calendar"),
    ("assets", "Assets"),
    ("fleet", "Fleet"),
    ("visitors", "Visitors"),
    ("documents", "Documents"),
    ("messaging", "Chat"),
    ("company", "Company settings"),
    ("audit", "Audit log"),
    ("reports", "Reports"),
    ("analytics", "Analytics"),
    ("siteconfig", "Site settings"),
    ("integrations", "Integrations"),
]
PLAN_MODULE_KEYS = [key for key, _label in PLAN_MODULE_LABELS]
PLAN_MODULE_CHOICES = PLAN_MODULE_LABELS


def plan_limit_choices():
    """Return the selectable module choices for plan forms."""
    return list(PLAN_MODULE_CHOICES)


def add_months(start: date, months: int) -> date:
    """Return the date that is ``months`` calendar months after ``start``."""
    month_index = start.month - 1 + months
    year = start.year + month_index // 12
    month = month_index % 12 + 1
    day = min(start.day, monthrange(year, month)[1])
    return date(year, month, day)


class Plan(TimeStampedModel):
    """Subscription plan with a price for the monthly, quarterly and annual cycle."""

    name = models.CharField(max_length=80, unique=True)
    slug = models.SlugField(max_length=90, unique=True, blank=True)
    description = models.TextField(blank=True)
    monthly_price = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"), validators=[MinValueValidator(Decimal("0"))])
    quarterly_price = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"), validators=[MinValueValidator(Decimal("0"))])
    annual_price = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"), validators=[MinValueValidator(Decimal("0"))])
    currency = models.CharField(max_length=3, default="USD")
    is_active = models.BooleanField(default=True)
    is_default = models.BooleanField(default=False)
    sort_order = models.PositiveIntegerField(default=0)
    max_users = models.PositiveIntegerField(default=0, blank=True, help_text="Maximum active users of a company on this plan. Use 0 for no limit.")
    allowed_modules = models.JSONField(default=list, blank=True, help_text="App labels of the business modules this plan allows. Leave empty to allow all modules.")

    class Meta:
        ordering = ["sort_order", "monthly_price", "name"]

    def __str__(self):
        return self.name

    @property
    def allowed_apps(self):
        """Return the set of allowed app labels, or None when every module is allowed."""
        if not self.allowed_modules:
            return None
        return set(PLAN_CORE_APPS) | set(self.allowed_modules)

    def allows_app(self, app_label: str) -> bool:
        """Return True when this plan allows the app. Core apps are always allowed."""
        if app_label in PLAN_CORE_APPS:
            return True
        allowed = self.allowed_apps
        if allowed is None:
            return True
        return app_label in allowed

    @property
    def module_summary(self) -> str:
        """Human readable list of allowed business modules."""
        if not self.allowed_modules:
            return "All modules"
        labels = dict(PLAN_MODULE_LABELS)
        return ", ".join(labels.get(key, key) for key in self.allowed_modules)

    @property
    def max_users_display(self) -> str:
        return str(self.max_users) if self.max_users else "Unlimited"

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.name)[:80] or "plan"
            slug = base
            counter = 1
            while Plan.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                counter += 1
                slug = f"{base}-{counter}"
            self.slug = slug
        self.currency = (self.currency or "USD").upper()
        super().save(*args, **kwargs)
        if self.is_default:
            Plan.objects.filter(is_default=True).exclude(pk=self.pk).update(is_default=False)

    def price_for(self, cycle: str) -> Decimal:
        """Return the price of this plan for a billing cycle."""
        return {
            "monthly": self.monthly_price,
            "quarterly": self.quarterly_price,
            "annual": self.annual_price,
        }.get(cycle, self.monthly_price)

    @classmethod
    def ensure_defaults(cls):
        """Create three starter plans when no plan exists yet."""
        if cls.objects.exists():
            return list(cls.objects.all())
        starter_modules = ["sales", "pos", "customers", "crm", "inventory", "warehouse", "suppliers", "procurement"]
        business_modules = starter_modules + [
            "accounting", "finance", "payroll", "hr", "projects", "helpdesk", "calendar",
            "reports", "analytics", "messaging", "documents", "company", "audit",
        ]
        defaults = [
            {"name": "Starter", "slug": "starter", "description": "For small teams that need the core modules.", "monthly_price": Decimal("29.00"), "quarterly_price": Decimal("79.00"), "annual_price": Decimal("290.00"), "sort_order": 1, "is_default": True, "max_users": 5, "allowed_modules": starter_modules},
            {"name": "Business", "slug": "business", "description": "For growing companies with more users and reports.", "monthly_price": Decimal("79.00"), "quarterly_price": Decimal("219.00"), "annual_price": Decimal("790.00"), "sort_order": 2, "max_users": 25, "allowed_modules": business_modules},
            {"name": "Enterprise", "slug": "enterprise", "description": "For large companies that need every module.", "monthly_price": Decimal("199.00"), "quarterly_price": Decimal("549.00"), "annual_price": Decimal("1990.00"), "sort_order": 3, "max_users": 0, "allowed_modules": []},
        ]
        created = []
        for data in defaults:
            plan, _ = cls.objects.get_or_create(slug=data["slug"], defaults=data)
            created.append(plan)
        return created

    @classmethod
    def default(cls):
        """Return the default active plan, falling back to the first active plan."""
        cls.ensure_defaults()
        plan = cls.objects.filter(is_active=True, is_default=True).first()
        if plan is None:
            plan = cls.objects.filter(is_active=True).order_by("sort_order", "monthly_price").first()
        return plan or cls.objects.order_by("sort_order", "monthly_price").first()


class Subscription(TimeStampedModel):
    """One billing subscription per company."""

    STATUS_CHOICES = [
        ("pending", "Pending payment"),
        ("trialing", "Trial"),
        ("active", "Active"),
        ("past_due", "Past due"),
        ("cancelled", "Cancelled"),
    ]

    company = models.OneToOneField("company.Company", on_delete=models.CASCADE, related_name="subscription")
    plan = models.ForeignKey(Plan, on_delete=models.PROTECT, related_name="subscriptions")
    cycle = models.CharField(max_length=12, choices=CYCLE_CHOICES, default="monthly")
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default="pending", db_index=True)
    started_at = models.DateField(default=timezone.localdate)
    current_period_start = models.DateField(default=timezone.localdate)
    current_period_end = models.DateField(default=timezone.localdate)
    amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    auto_renew = models.BooleanField(default=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["company__name"]

    def __str__(self):
        return f"{self.company} - {self.plan} ({self.get_cycle_display()})"

    @property
    def effective_status(self) -> str:
        """Return the status taking the period end date into account."""
        today = timezone.localdate()
        if self.status in {"active", "trialing"} and self.current_period_end < today:
            return "past_due"
        return self.status

    @property
    def is_usable(self) -> bool:
        """Return True while the company is allowed to use the app."""
        today = timezone.localdate()
        if self.status in {"active", "trialing", "cancelled"} and self.current_period_end >= today:
            return True
        return False

    @property
    def days_left(self) -> int:
        remaining = (self.current_period_end - timezone.localdate()).days
        return remaining if remaining > 0 else 0

    @property
    def status_label(self) -> str:
        return dict(self.STATUS_CHOICES).get(self.effective_status, self.effective_status)


class SubscriptionInvoice(TimeStampedModel):
    """Invoice for one paid billing period of a subscription."""

    STATUS_CHOICES = [("unpaid", "Unpaid"), ("paid", "Paid"), ("void", "Void")]

    number = models.CharField(max_length=30, unique=True, blank=True)
    company = models.ForeignKey("company.Company", on_delete=models.CASCADE, related_name="billing_invoices")
    subscription = models.ForeignKey(Subscription, on_delete=models.CASCADE, related_name="invoices")
    plan = models.ForeignKey(Plan, null=True, blank=True, on_delete=models.SET_NULL, related_name="invoices")
    cycle = models.CharField(max_length=12, choices=CYCLE_CHOICES, default="monthly")
    period_start = models.DateField()
    period_end = models.DateField()
    amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    currency = models.CharField(max_length=3, default="USD")
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default="unpaid", db_index=True)
    issued_at = models.DateField(default=timezone.localdate)
    due_at = models.DateField()
    paid_at = models.DateTimeField(null=True, blank=True)
    payment_method = models.CharField(max_length=40, blank=True)
    reference = models.CharField(max_length=120, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-issued_at", "-id"]

    def __str__(self):
        return f"{self.number} ({self.get_status_display()})"

    def save(self, *args, **kwargs):
        if not self.number:
            self.number = next_number(SubscriptionInvoice, "number", "SUB-", padding=5)
        super().save(*args, **kwargs)
