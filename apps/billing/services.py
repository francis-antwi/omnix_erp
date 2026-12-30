"""Billing services: subscriptions, invoices, payments and period calculations."""

from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import PLAN_CORE_APPS, CYCLE_MONTHS, Plan, Subscription, SubscriptionInvoice, add_months


def resolve_plan(value=None) -> Plan:
    """Return a plan from an instance, ID or slug, or the default plan."""
    if isinstance(value, Plan):
        return value
    Plan.ensure_defaults()
    if value not in (None, ""):
        text = str(value).strip()
        plan = Plan.objects.filter(pk=int(text)).first() if text.isdigit() else Plan.objects.filter(slug=text).first()
        if plan is not None:
            return plan
    return Plan.default()


@transaction.atomic
def create_subscription(company, plan=None, cycle: str = "monthly", trial_days=None) -> Subscription:
    """Create the company subscription and the first invoice. Returns the existing row if any."""
    existing = Subscription.objects.filter(company=company).first()
    if existing is not None:
        return existing
    plan = resolve_plan(plan)
    cycle = cycle if cycle in CYCLE_MONTHS else "monthly"
    if trial_days is None:
        trial_days = int(getattr(settings, "BILLING_TRIAL_DAYS", 14) or 0)
    today = timezone.localdate()
    months = CYCLE_MONTHS[cycle]
    if trial_days > 0:
        status = "trialing"
        period_end = today + timedelta(days=trial_days)
        first_start = period_end
    else:
        status = "pending"
        period_end = today
        first_start = today
    amount = plan.price_for(cycle)
    subscription = Subscription.objects.create(
        company=company,
        plan=plan,
        cycle=cycle,
        status=status,
        started_at=today,
        current_period_start=today,
        current_period_end=period_end,
        amount=amount,
    )
    SubscriptionInvoice.objects.create(
        company=company,
        subscription=subscription,
        plan=plan,
        cycle=cycle,
        period_start=first_start,
        period_end=add_months(first_start, months),
        amount=amount,
        currency=plan.currency,
        due_at=first_start,
    )
    return subscription


@transaction.atomic
def mark_invoice_paid(invoice: SubscriptionInvoice, method: str = "Manual", reference: str = "", actor=None) -> SubscriptionInvoice:
    """Mark an invoice paid and activate or extend the subscription for one cycle."""
    if invoice.status == "paid":
        return invoice
    today = timezone.localdate()
    subscription = invoice.subscription
    if subscription is not None:
        covered = (
            subscription.current_period_start == invoice.period_start
            and subscription.current_period_end == invoice.period_end
        )
        if covered:
            # Auto renewal already applied this period to the subscription.
            subscription.status = "active"
            subscription.cancelled_at = None
            subscription.save(update_fields=["status", "cancelled_at"])
        else:
            base = today
            if subscription.status in {"active", "trialing"} and subscription.current_period_end and subscription.current_period_end > today:
                base = subscription.current_period_end
            months = CYCLE_MONTHS.get(subscription.cycle, 1)
            end = add_months(base, months)
            subscription.status = "active"
            subscription.current_period_start = base
            subscription.current_period_end = end
            subscription.amount = subscription.plan.price_for(subscription.cycle)
            subscription.cancelled_at = None
            subscription.auto_renew = True
            subscription.save()
            invoice.period_start = base
            invoice.period_end = end
    invoice.status = "paid"
    invoice.paid_at = timezone.now()
    invoice.payment_method = (method or "Manual")[:40]
    invoice.reference = (reference or "")[:120]
    invoice.save()
    return invoice


def renew_subscription(subscription: Subscription, actor=None) -> SubscriptionInvoice:
    """Create the unpaid invoice for the next billing period (returns the open one if it exists)."""
    today = timezone.localdate()
    base = subscription.current_period_end if subscription.current_period_end and subscription.current_period_end > today else today
    existing = subscription.invoices.filter(status="unpaid", period_start=base).first()
    if existing is not None:
        return existing
    months = CYCLE_MONTHS.get(subscription.cycle, 1)
    plan = subscription.plan
    return SubscriptionInvoice.objects.create(
        company=subscription.company,
        subscription=subscription,
        plan=plan,
        cycle=subscription.cycle,
        period_start=base,
        period_end=add_months(base, months),
        amount=plan.price_for(subscription.cycle),
        currency=plan.currency,
        due_at=base,
    )


def change_subscription(subscription: Subscription, plan=None, cycle: str = "monthly", actor=None) -> Subscription:
    """Change the plan or billing cycle of a subscription."""
    subscription.plan = resolve_plan(plan)
    subscription.cycle = cycle if cycle in CYCLE_MONTHS else "monthly"
    subscription.amount = subscription.plan.price_for(subscription.cycle)
    subscription.save()
    return subscription


def cancel_subscription(subscription: Subscription, actor=None) -> Subscription:
    """Stop future renewal. The company keeps access until the period end."""
    subscription.status = "cancelled"
    subscription.auto_renew = False
    subscription.cancelled_at = timezone.now()
    subscription.save()
    return subscription


def subscription_for_company(company):
    """Return the company subscription with its plan, or None."""
    if company is None:
        return None
    return Subscription.objects.filter(company=company).select_related("plan").first()


def subscription_for_request(request):
    """Return the subscription for the request company, queried at most once per request."""
    company = getattr(request, "company", None)
    if company is None:
        return None
    if not hasattr(request, "_erp_subscription"):
        request._erp_subscription = subscription_for_company(company)
    return request._erp_subscription


def allowed_apps_for_request(request):
    """Return the allowed app labels for the request company, or None when no limit applies."""
    subscription = subscription_for_request(request)
    if subscription is None:
        return None
    return subscription.plan.allowed_apps


def allowed_apps_for_company(company):
    """Return the set of allowed app labels for a company, or None when no limit applies."""
    subscription = subscription_for_company(company)
    if subscription is None:
        return None
    return subscription.plan.allowed_apps


def module_allowed(company, app_label: str) -> bool:
    """Return True when the company plan allows the module app."""
    if app_label in PLAN_CORE_APPS:
        return True
    allowed = allowed_apps_for_company(company)
    return True if allowed is None else app_label in allowed


def user_limit_for_company(company):
    """Return the maximum number of active users for the company, or None when unlimited."""
    subscription = subscription_for_company(company)
    if subscription is None:
        return None
    limit = int(subscription.plan.max_users or 0)
    return limit if limit > 0 else None


def active_seat_count(company) -> int:
    """Count the active non-superuser users of the company."""
    from apps.accounts.models import User

    if company is None:
        return 0
    return User.objects.filter(company=company, is_active=True, is_superuser=False).count()


def ensure_seat_available(company, adding: int = 1, exclude_user=None) -> None:
    """Raise BusinessRuleError when the company has no free seat left for its plan."""
    from apps.accounts.models import User
    from apps.core.exceptions import BusinessRuleError

    limit = user_limit_for_company(company)
    if limit is None or company is None:
        return
    queryset = User.objects.filter(company=company, is_active=True, is_superuser=False)
    if exclude_user is not None and getattr(exclude_user, "pk", None):
        queryset = queryset.exclude(pk=exclude_user.pk)
    if queryset.count() + adding > limit:
        raise BusinessRuleError(
            f"Your plan allows {limit} active user(s). Deactivate a user or upgrade the plan first."
        )


def set_auto_renew(subscription: Subscription, enabled: bool, actor=None) -> Subscription:
    """Turn automatic renewal on or off for a subscription."""
    subscription.auto_renew = bool(enabled)
    if enabled and subscription.status == "cancelled":
        today = timezone.localdate()
        subscription.status = "active" if subscription.current_period_end >= today else "past_due"
        subscription.cancelled_at = None
    subscription.save()
    return subscription


def reactivate_subscription(subscription: Subscription, actor=None) -> Subscription:
    """Undo a cancellation. An expired period goes back to past due until an invoice is paid."""
    today = timezone.localdate()
    subscription.status = "active" if subscription.current_period_end >= today else "past_due"
    subscription.auto_renew = True
    subscription.cancelled_at = None
    subscription.save()
    return subscription


def _next_period_invoice(subscription: Subscription, base):
    """Return the open invoice for the period starting at base, creating it when missing."""
    months = CYCLE_MONTHS.get(subscription.cycle, 1)
    plan = subscription.plan
    invoice = subscription.invoices.filter(status="unpaid", period_start=base).order_by("id").first()
    if invoice is None:
        invoice = SubscriptionInvoice.objects.create(
            company=subscription.company,
            subscription=subscription,
            plan=plan,
            cycle=subscription.cycle,
            period_start=base,
            period_end=add_months(base, months),
            amount=plan.price_for(subscription.cycle),
            currency=plan.currency,
            due_at=base,
        )
    return invoice


def _send_renewal_email(subscription: Subscription, invoices: list) -> None:
    """Tell the company billing contacts that the subscription renewed and needs payment."""
    from django.conf import settings
    from django.core.mail import send_mail

    from apps.accounts.models import User

    company = subscription.company
    recipients = set()
    if getattr(company, "email", ""):
        recipients.add(company.email)
    for user in User.objects.filter(company=company, is_active=True, is_superuser=False).select_related("role"):
        if user.email and getattr(user.role, "slug", "") in {"administrator", "super-admin"}:
            recipients.add(user.email)
    if not recipients:
        return
    lines = [
        f"Hello {company.name},",
        "",
        f"Your {subscription.plan.name} subscription ({subscription.get_cycle_display()}) renewed automatically.",
        f"The new period runs from {subscription.current_period_start:%Y-%m-%d} to {subscription.current_period_end:%Y-%m-%d}.",
        "",
        "Invoices to pay:",
    ]
    for invoice in invoices:
        lines.append(
            f"- {invoice.number}: {invoice.currency} {invoice.amount:.2f} for {invoice.period_start:%Y-%m-%d} to {invoice.period_end:%Y-%m-%d}"
        )
    site_url = (getattr(settings, "SITE_URL", "") or "").rstrip("/")
    if site_url:
        lines.extend(["", f"Open billing: {site_url}/billing/"])
    lines.extend(["", "Your access stays on while the invoice is unpaid. Contact the platform administrator after you pay."])
    send_mail(
        f"Subscription renewed: {subscription.plan.name}",
        "\n".join(lines),
        settings.DEFAULT_FROM_EMAIL,
        sorted(recipients),
        fail_silently=True,
    )


@transaction.atomic
def run_auto_renewals_for_subscription(subscription: Subscription, today=None, notify: bool = True) -> list:
    """Renew one active subscription when its period has ended. Returns the renewal invoices."""
    today = today or timezone.localdate()
    if not subscription.auto_renew or subscription.status != "active":
        return []
    if not subscription.current_period_end or subscription.current_period_end > today:
        return []
    invoices = []
    guard = 0
    while subscription.current_period_end and subscription.current_period_end <= today and guard < 60:
        guard += 1
        base = subscription.current_period_end
        invoice = _next_period_invoice(subscription, base)
        end = invoice.period_end
        if end is None or end <= base:
            break
        subscription.current_period_start = invoice.period_start
        subscription.current_period_end = end
        subscription.amount = subscription.plan.price_for(subscription.cycle)
        subscription.status = "active"
        subscription.save()
        invoices.append(invoice)
    if invoices and notify:
        _send_renewal_email(subscription, invoices)
    return invoices


@transaction.atomic
def run_auto_renewals_for_company(company, today=None, notify: bool = True) -> list:
    """Renew the company subscription when auto renewal is due."""
    subscription = Subscription.objects.filter(company=company).select_related("plan").first()
    if subscription is None:
        return []
    return run_auto_renewals_for_subscription(subscription, today=today, notify=notify)


def run_auto_renewals(today=None, notify: bool = True) -> list:
    """Renew every active auto-renew subscription whose period has ended."""
    today = today or timezone.localdate()
    renewed = []
    queryset = Subscription.objects.filter(
        auto_renew=True, status="active", current_period_end__lte=today
    ).select_related("company", "plan")
    for subscription in queryset:
        renewed.extend(run_auto_renewals_for_subscription(subscription, today=today, notify=notify))
    return renewed
