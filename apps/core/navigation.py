"""Sidebar navigation: one row per app. Each app page lists its screens as cards."""

from django.urls import NoReverseMatch, reverse

from .permissions import user_has_perm
from .registry import get_modules

# Title, icon and short description for each app row and its hub page.
APP_META = {
    "dashboard": ("Dashboard", "bi-speedometer2", "Your company overview and key numbers."),
    "crm": ("CRM", "bi-people", "Leads, opportunities, contacts and campaigns."),
    "customers": ("Customers", "bi-person-badge", "Customer records."),
    "sales": ("Sales", "bi-receipt", "Quotations, orders, invoices and payments."),
    "pos": ("Point of Sale", "bi-cash-register", "Cashier terminal, sessions and orders."),
    "suppliers": ("Suppliers", "bi-truck", "Supplier records."),
    "procurement": ("Procurement", "bi-bag-check", "Requests, purchase orders and vendor payments."),
    "warehouse": ("Warehouses", "bi-building", "Warehouse records."),
    "inventory": ("Inventory", "bi-boxes", "Products, categories, stock and transfers."),
    "accounting": ("Accounting", "bi-journal-bookmark", "Accounts, journal entries and budgets."),
    "finance": ("Finance", "bi-cash-coin", "Bank accounts, reconciliation and expenses."),
    "payroll": ("Payroll", "bi-wallet2", "Payslips, salary structures and taxes."),
    "hr": ("People / HR", "bi-person-vcard", "Employees, leave, hiring, training and reviews."),
    "projects": ("Projects", "bi-kanban", "Projects, tasks and time entries."),
    "helpdesk": ("Helpdesk", "bi-life-preserver", "Support tickets, categories and SLAs."),
    "calendar": ("Calendar", "bi-calendar-event", "Events and schedules."),
    "assets": ("Assets", "bi-pc-display", "Assets, categories, assignments and maintenance."),
    "fleet": ("Fleet", "bi-car-front", "Vehicles, drivers, fuel and trips."),
    "visitors": ("Visitors", "bi-person-walking", "Visitors and visits."),
    "documents": ("Documents", "bi-folder2-open", "Documents and categories."),
    "analytics": ("Analytics", "bi-graph-up-arrow", "AI assistant and data insights."),
    "reports": ("Reports", "bi-file-earmark-bar-graph", "Report builder and scheduled reports."),
    "audit": ("Audit log", "bi-shield-check", "History of changes and actions."),
    "messaging": ("Chat", "bi-chat-dots", "Team chat."),
    "notifications": ("Notifications", "bi-bell", "Alerts and reminders."),
    "company": ("Company", "bi-building-gear", "Branches and fiscal years."),
    "accounts": ("Team & roles", "bi-people", "Team members and their roles."),
    "siteconfig": ("Site settings", "bi-gear", "Site name, theme and settings."),
    "integrations": ("Integrations", "bi-plug", "Integrations, webhooks and logs."),
}

SECTION_DEFS = [
    ("Overview", ["dashboard"]),
    ("Sales & CRM", ["crm", "customers", "sales", "pos"]),
    ("Supply Chain", ["suppliers", "procurement", "warehouse", "inventory"]),
    ("Finance", ["accounting", "finance", "payroll"]),
    ("People", ["hr", "projects", "helpdesk", "calendar"]),
    ("Operations", ["assets", "fleet", "visitors", "documents"]),
    ("Insights", ["analytics", "reports", "audit"]),
    ("Workspace", ["messaging", "notifications", "company", "accounts", "siteconfig", "integrations"]),
]

EXTRA_LINKS = [
    ("dashboard", "Dashboard", "bi-speedometer2", "dashboard:home"),
    ("messaging", "Chat", "bi-chat-dots", "messaging:chat"),
    ("analytics", "AI Assistant", "bi-stars", "analytics:assistant"),
    ("reports", "Report Builder", "bi-file-earmark-bar-graph", "reports:builder"),
    ("pos", "POS Terminal", "bi-cash-register", "pos:terminal"),
]

EXTRA_DESCRIPTIONS = {
    "dashboard": "Open the company dashboard.",
    "messaging": "Chat with your team.",
    "analytics": "Ask the AI assistant about your data.",
    "reports": "Build and run reports.",
    "pos": "Open the cashier terminal and start a sale.",
}


def _allowed_app_labels(user, company):
    """Return allowed app labels for the user company plan, or None for all apps."""
    if getattr(user, "is_superuser", False):
        return None
    from apps.billing.services import allowed_apps_for_company

    return allowed_apps_for_company(company)


def app_meta(app_label: str):
    """Return (label, icon, description) for an app."""
    return APP_META.get(app_label, (app_label.replace("_", " ").title(), "bi-grid", ""))


def app_cards(user, app_label: str, modules=None) -> list[dict]:
    """Return the screens of one app that the user's role allows."""
    if not user_has_perm(user, f"{app_label}.view"):
        return []
    if modules is None:
        modules = get_modules()
    cards = []
    for link_app, label, icon, url_name in EXTRA_LINKS:
        if link_app != app_label:
            continue
        try:
            url = reverse(url_name)
        except NoReverseMatch:
            continue
        cards.append(
            {
                "label": label,
                "url": url,
                "icon": icon,
                "description": EXTRA_DESCRIPTIONS.get(app_label, ""),
            }
        )
    for module in modules:
        if module.app_label != app_label:
            continue
        try:
            url = reverse(module.url_list_name)
        except NoReverseMatch:
            continue
        cards.append(
            {
                "label": module.label,
                "url": url,
                "icon": module.icon,
                "description": module.description,
            }
        )
    return cards


_UNSET = object()


def build_navigation(user, company=None, allowed_apps=_UNSET) -> list[dict]:
    """Return a short menu: one row per allowed app, not every screen."""
    allowed = _allowed_app_labels(user, company) if allowed_apps is _UNSET else allowed_apps
    modules = get_modules()

    def app_allowed(app_label: str) -> bool:
        return allowed is None or app_label in allowed

    apps_in_order = []
    for _title, apps in SECTION_DEFS:
        apps_in_order.extend(apps)
    for module in modules:
        if module.app_label not in apps_in_order:
            apps_in_order.append(module.app_label)
    # Apps that only have an extra link (no registry modules).
    for app_label, _label, _icon, _url_name in EXTRA_LINKS:
        if app_label not in apps_in_order:
            apps_in_order.append(app_label)

    app_items = {}
    for app_label in apps_in_order:
        if app_label in app_items or not app_allowed(app_label):
            continue
        cards = app_cards(user, app_label, modules)
        if not cards:
            app_items[app_label] = None
            continue
        label, icon, _description = app_meta(app_label)
        if len(cards) == 1:
            only = cards[0]
            app_items[app_label] = {"label": label, "url": only["url"], "icon": icon}
        else:
            try:
                hub_url = reverse("module_hub", args=[app_label])
            except NoReverseMatch:
                app_items[app_label] = {"label": label, "url": cards[0]["url"], "icon": icon}
            else:
                app_items[app_label] = {"label": label, "url": hub_url, "icon": icon}

    sections = []
    placed = set()
    for title, apps in SECTION_DEFS:
        items = []
        for app_label in apps:
            if app_label in placed:
                continue
            placed.add(app_label)
            item = app_items.get(app_label)
            if item:
                items.append(item)
        if items:
            sections.append({"title": title, "items": items})
    leftover = [app for app, item in app_items.items() if item and app not in placed]
    if leftover:
        sections.append({"title": "More", "items": [app_items[app] for app in leftover]})
    if getattr(user, "is_authenticated", False):
        try:
            billing_item = {"label": "Billing", "url": reverse("billing:overview"), "icon": "bi-credit-card"}
        except NoReverseMatch:
            billing_item = None
        if billing_item is not None:
            workspace = next((section for section in sections if section["title"] == "Workspace"), None)
            if workspace is not None:
                workspace["items"].append(billing_item)
            else:
                sections.append({"title": "Workspace", "items": [billing_item]})
    if getattr(user, "is_superuser", False):
        items = []
        for label, icon, url_name in (
            ("Developer overview", "bi-code-slash", "developer:home"),
            ("Manage users", "bi-people", "developer:users"),
            ("Companies", "bi-buildings", "developer:companies"),
            ("Billing admin", "bi-credit-card", "developer:billing"),
            ("Plans", "bi-tags", "developer:plans"),
        ):
            try:
                items.append({"label": label, "url": reverse(url_name), "icon": icon})
            except NoReverseMatch:
                continue
        if items:
            sections.insert(0, {"title": "Developer", "items": items})
    return sections
