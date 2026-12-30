"""Developer dashboard views: manage all users, companies, subscriptions and plans."""

from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.accounts.models import Role, User
from apps.billing import services as billing
from apps.billing.models import Plan, Subscription, SubscriptionInvoice
from apps.company.models import Company
from apps.core.crud import style_form

from .forms import DeveloperUserForm, PlanForm, SubscriptionForm


def superuser_required(view):
    """Allow only signed-in superusers (the platform developer)."""

    @wraps(view)
    @login_required
    def wrapper(request, *args, **kwargs):
        if not request.user.is_superuser:
            raise PermissionDenied("Only the platform developer can open this page.")
        return view(request, *args, **kwargs)

    return wrapper


def _subscription_map():
    return {subscription.company_id: subscription for subscription in Subscription.objects.select_related("plan")}


@superuser_required
def home(request):
    """Overview of companies, users and billing."""
    Plan.ensure_defaults()
    subscriptions = list(Subscription.objects.select_related("company", "plan"))
    counts = {
        "total": len(subscriptions),
        "active": sum(1 for item in subscriptions if item.is_usable and item.effective_status == "active"),
        "trialing": sum(1 for item in subscriptions if item.is_usable and item.effective_status == "trialing"),
        "blocked": sum(1 for item in subscriptions if not item.is_usable),
    }
    subscription_map = {item.company_id: item for item in subscriptions}
    unpaid = list(SubscriptionInvoice.objects.filter(status="unpaid").select_related("company", "plan", "subscription").order_by("due_at", "id"))
    recent_companies = []
    for company in Company.objects.annotate(user_count=Count("users")).order_by("-created_at")[:6]:
        recent_companies.append({"company": company, "subscription": subscription_map.get(company.pk), "user_count": company.user_count})
    context = {
        "company_count": Company.objects.count(),
        "company_active_count": Company.objects.filter(is_active=True).count(),
        "user_count": User.objects.count(),
        "user_active_count": User.objects.filter(is_active=True).count(),
        "superuser_count": User.objects.filter(is_superuser=True).count(),
        "subscription_counts": counts,
        "unpaid_count": len(unpaid),
        "unpaid_invoices": unpaid[:6],
        "recent_companies": recent_companies,
        "recent_users": User.objects.select_related("company", "role").order_by("-date_joined")[:6],
    }
    return render(request, "developer/home.html", context)


@superuser_required
def users(request):
    """List, search and filter every user across all companies."""
    queryset = User.objects.select_related("company", "role").order_by("first_name", "last_name", "email")
    query = (request.GET.get("q") or "").strip()
    if query:
        queryset = queryset.filter(
            Q(email__icontains=query)
            | Q(first_name__icontains=query)
            | Q(last_name__icontains=query)
            | Q(company__name__icontains=query)
        )
    company_id = request.GET.get("company") or ""
    if company_id.isdigit():
        queryset = queryset.filter(company_id=int(company_id))
    status_filter = request.GET.get("status") or ""
    if status_filter == "active":
        queryset = queryset.filter(is_active=True)
    elif status_filter == "inactive":
        queryset = queryset.filter(is_active=False)
    elif status_filter == "staff":
        queryset = queryset.filter(Q(is_staff=True) | Q(is_superuser=True))
    paginator = Paginator(queryset, 25)
    page_obj = paginator.get_page(request.GET.get("page"))
    context = {
        "page_obj": page_obj,
        "total_count": paginator.count,
        "query": query,
        "company_filter": company_id,
        "status_filter": status_filter,
        "companies": Company.objects.order_by("name"),
    }
    return render(request, "developer/users.html", context)


def _seat_error(target, company, will_active, will_superuser):
    """Return an error text when a user change breaks the company plan seat limit."""
    if not will_active or will_superuser or company is None:
        return ""
    if target is not None and target.pk and target.is_active and not target.is_superuser and target.company_id == company.pk:
        return ""
    from apps.billing.services import ensure_seat_available
    from apps.core.exceptions import BusinessRuleError

    exclude = target if (target is not None and target.pk and target.company_id == company.pk) else None
    try:
        ensure_seat_available(company, exclude_user=exclude)
    except BusinessRuleError as exc:
        return str(exc)
    return ""


@superuser_required
def user_create(request):
    """Create a user and assign a company and role."""
    if request.method == "POST":
        form = DeveloperUserForm(request.POST, request=request)
        if form.is_valid():
            error = _seat_error(
                None,
                form.cleaned_data.get("company"),
                form.cleaned_data.get("is_active", True),
                form.cleaned_data.get("is_superuser", False),
            )
            if error:
                form.add_error("company", error)
            else:
                user = form.save()
                messages.success(request, f"User {user.email} created.")
                return redirect("developer:users")
    else:
        form = DeveloperUserForm(
            request=request,
            initial={
                "is_active": True,
                "company": getattr(request.company, "pk", None),
                "role": Role.objects.filter(slug="employee").first(),
            },
        )
    style_form(form)
    return render(request, "developer/user_form.html", {"form": form, "target": None})


@superuser_required
def user_edit(request, pk):
    """Edit any user: details, company, role, flags and password."""
    target = get_object_or_404(User, pk=pk)
    if request.method == "POST":
        form = DeveloperUserForm(request.POST, instance=target, request=request)
        if form.is_valid():
            error = _seat_error(
                target,
                form.cleaned_data.get("company"),
                form.cleaned_data.get("is_active", target.is_active),
                form.cleaned_data.get("is_superuser", target.is_superuser),
            )
            if error:
                form.add_error("company", error)
            else:
                user = form.save()
                messages.success(request, f"User {user.email} updated.")
                return redirect("developer:users")
    else:
        form = DeveloperUserForm(instance=target, request=request)
    style_form(form)
    return render(request, "developer/user_form.html", {"form": form, "target": target})


@superuser_required
@require_POST
def user_toggle(request, pk):
    """Activate or deactivate a user."""
    target = get_object_or_404(User, pk=pk)
    if target.pk == request.user.pk:
        messages.error(request, "You cannot deactivate your own account.")
    else:
        error = ""
        if not target.is_active:
            error = _seat_error(target, target.company, True, target.is_superuser)
        if error:
            messages.error(request, error)
        else:
            target.is_active = not target.is_active
            target.save(update_fields=["is_active"])
            messages.success(request, f"{target.email} is now {'active' if target.is_active else 'inactive'}.")
    return redirect("developer:users")


@superuser_required
def companies(request):
    """List all companies with their subscription summary."""
    queryset = Company.objects.annotate(user_count=Count("users")).order_by("name")
    query = (request.GET.get("q") or "").strip()
    if query:
        queryset = queryset.filter(Q(name__icontains=query) | Q(email__icontains=query) | Q(slug__icontains=query))
    subscription_map = _subscription_map()
    rows = [
        {"company": company, "subscription": subscription_map.get(company.pk), "user_count": company.user_count}
        for company in queryset[:300]
    ]
    return render(request, "developer/companies.html", {"rows": rows, "query": query, "total_count": queryset.count()})


@superuser_required
@require_POST
def company_toggle(request, pk):
    """Activate or deactivate a company."""
    company = get_object_or_404(Company, pk=pk)
    company.is_active = not company.is_active
    company.save(update_fields=["is_active"])
    messages.success(request, f"{company.name} is now {'active' if company.is_active else 'inactive'}.")
    return redirect("developer:companies")


@superuser_required
def company_detail(request, pk):
    """Company page: users, subscription, invoices and billing actions."""
    company = get_object_or_404(Company, pk=pk)
    Plan.ensure_defaults()
    subscription = Subscription.objects.filter(company=company).select_related("plan").first()
    billing.run_auto_renewals_for_company(company)
    subscription = Subscription.objects.filter(company=company).select_related("plan").first()
    if request.method == "POST":
        action = request.POST.get("action", "")
        if action == "toggle_company":
            company.is_active = not company.is_active
            company.save(update_fields=["is_active"])
            messages.success(request, f"{company.name} is now {'active' if company.is_active else 'inactive'}.")
            return redirect("developer:company_detail", pk=company.pk)
        if action == "start":
            form = SubscriptionForm(request.POST)
            if form.is_valid():
                created = billing.create_subscription(company, form.cleaned_data["plan"], form.cleaned_data["cycle"], trial_days=0)
                messages.success(request, f"Subscription created for {created.plan.name} ({created.get_cycle_display()}). Mark the invoice paid to activate it.")
                return redirect("developer:company_detail", pk=company.pk)
            messages.error(request, "Choose a plan and a billing cycle.")
            return redirect("developer:company_detail", pk=company.pk)
        if subscription is None:
            messages.error(request, "This company has no subscription yet. Start one first.")
            return redirect("developer:company_detail", pk=company.pk)
        if action == "change_plan":
            form = SubscriptionForm(request.POST)
            if form.is_valid():
                billing.change_subscription(subscription, form.cleaned_data["plan"], form.cleaned_data["cycle"], actor=request.user)
                messages.success(request, f"Subscription changed to {subscription.plan.name} ({subscription.get_cycle_display()}).")
            else:
                messages.error(request, "Choose a plan and a billing cycle.")
            return redirect("developer:company_detail", pk=company.pk)
        if action == "pay_invoice":
            invoice = get_object_or_404(SubscriptionInvoice, pk=request.POST.get("invoice_id"), company=company)
            if invoice.status != "unpaid":
                messages.error(request, f"Invoice {invoice.number} is already {invoice.get_status_display().lower()}.")
            else:
                billing.mark_invoice_paid(invoice, method=request.POST.get("payment_method", "Manual"), reference=request.POST.get("reference", ""), actor=request.user)
                messages.success(request, f"Invoice {invoice.number} marked paid. Subscription is active until {subscription.current_period_end:%Y-%m-%d}.")
            return redirect("developer:company_detail", pk=company.pk)
        if action == "renew":
            invoice = billing.renew_subscription(subscription, actor=request.user)
            messages.success(request, f"Invoice {invoice.number} is ready for {invoice.period_start:%Y-%m-%d} to {invoice.period_end:%Y-%m-%d}. Mark it paid after payment.")
            return redirect("developer:company_detail", pk=company.pk)
        if action == "toggle_auto_renew":
            enabled = not subscription.auto_renew
            billing.set_auto_renew(subscription, enabled, actor=request.user)
            if enabled:
                messages.success(request, "Auto renewal turned on. The next period renews at the period end.")
            else:
                messages.success(request, "Auto renewal turned off. Access ends at the current period end.")
            return redirect("developer:company_detail", pk=company.pk)
        if action == "cancel":
            billing.cancel_subscription(subscription, actor=request.user)
            messages.success(request, "Subscription cancelled. The company keeps access until the period end.")
            return redirect("developer:company_detail", pk=company.pk)
        if action == "reactivate":
            billing.reactivate_subscription(subscription, actor=request.user)
            messages.success(request, "Subscription reactivated.")
            return redirect("developer:company_detail", pk=company.pk)
        messages.error(request, "Unknown action.")
        return redirect("developer:company_detail", pk=company.pk)
    sub_form = SubscriptionForm(
        initial={
            "plan": subscription.plan_id if subscription else (Plan.default().pk if Plan.default() else None),
            "cycle": subscription.cycle if subscription else "monthly",
        }
    )
    style_form(sub_form)
    context = {
        "company": company,
        "subscription": subscription,
        "users": list(company.users.select_related("role", "branch").order_by("first_name", "last_name")[:100]),
        "user_count": company.users.count(),
        "invoices": list(SubscriptionInvoice.objects.filter(company=company).select_related("plan").order_by("-issued_at", "-id")[:50]),
        "sub_form": sub_form,
        "unpaid_invoices": list(SubscriptionInvoice.objects.filter(company=company, status="unpaid").order_by("due_at", "id")),
    }
    return render(request, "developer/company_detail.html", context)


@superuser_required
def billing_overview(request):
    """All subscriptions and recent invoices."""
    Plan.ensure_defaults()
    billing.run_auto_renewals()
    subscriptions = list(Subscription.objects.select_related("company", "plan").order_by("company__name"))
    invoices = list(SubscriptionInvoice.objects.select_related("company", "plan").order_by("-issued_at", "-id")[:100])
    context = {
        "subscriptions": subscriptions,
        "invoices": invoices,
        "active_count": sum(1 for item in subscriptions if item.is_usable),
        "blocked_count": sum(1 for item in subscriptions if not item.is_usable),
        "unpaid_count": sum(1 for item in invoices if item.status == "unpaid"),
    }
    return render(request, "developer/billing.html", context)


@superuser_required
def plans(request):
    """List billing plans and their prices."""
    Plan.ensure_defaults()
    return render(request, "developer/plans.html", {"plans": Plan.objects.order_by("sort_order", "monthly_price", "name")})


@superuser_required
def plan_create(request):
    """Create a billing plan."""
    if request.method == "POST":
        form = PlanForm(request.POST)
        if form.is_valid():
            plan = form.save()
            messages.success(request, f"Plan {plan.name} created.")
            return redirect("developer:plans")
    else:
        form = PlanForm(initial={"currency": "USD", "is_active": True, "sort_order": 10})
    style_form(form)
    return render(request, "developer/plan_form.html", {"form": form, "target": None})


@superuser_required
def plan_edit(request, pk):
    """Edit a billing plan and its prices."""
    target = get_object_or_404(Plan, pk=pk)
    if request.method == "POST":
        form = PlanForm(request.POST, instance=target)
        if form.is_valid():
            plan = form.save()
            messages.success(request, f"Plan {plan.name} updated.")
            return redirect("developer:plans")
    else:
        form = PlanForm(instance=target)
    style_form(form)
    return render(request, "developer/plan_form.html", {"form": form, "target": target})
