"""AI assistant tools: function-calling definitions and executors.

Each tool is a JSON-schema definition (for OpenAI-compatible function calling)
plus a Python executor that runs against the tenant company with permission
checks. The assistant uses these tools to read and act on system data.
"""

import json
import logging
from decimal import Decimal
from typing import Any

from apps.core.permissions import user_has_perm

logger = logging.getLogger(__name__)


def _ser(value):
    """Convert Django/Decimal values to JSON-friendly types."""
    if isinstance(value, Decimal):
        return float(value)
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return value


def _ok(data: Any) -> dict:
    return {"success": True, "data": data}


def _err(msg: str) -> dict:
    return {"success": False, "error": msg}


def _check_perm(user, perm: str) -> bool:
    return user_has_perm(user, perm)


def _audit(company, user, tool: str, obj, action: str, params: dict, new_values: dict | None = None):
    """Record an audit row for a write executed by the AI assistant.

    Never raises: auditing must not break the tool result.
    """
    try:
        from apps.audit.services import record_audit

        return record_audit(
            user=user,
            company=company,
            action=action,
            obj=obj,
            object_repr=str(obj)[:200],
            new_values=new_values,
            reason=f"AI assistant tool: {tool}",
            metadata={
                "source": "ai_assistant",
                "tool": tool,
                "params": params,
            },
        )
    except Exception:  # pragma: no cover - auditing must never break a tool
        logger.exception("Failed to write AI tool audit log")
        return None


def _audit_params(params: dict) -> dict:
    """Make tool params JSON-safe for the audit metadata."""
    try:
        return json.loads(json.dumps(params, default=str))
    except Exception:  # pragma: no cover - never break a tool on bad params
        return {"raw": str(params)[:1000]}


# ---------------------------------------------------------------- definitions ----
TOOL_DEFINITIONS = [
    {
        "type": "function",
        "function": {
            "name": "search_records",
            "description": "Search across all ERP modules (customers, products, invoices, employees, etc.) for a text query.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Text to search for."},
                    "limit": {"type": "integer", "description": "Max results per module.", "default": 5},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_dashboard_metrics",
            "description": "Get key business metrics: revenue, profit, cash, receivables, payables, inventory value, employee count, open tickets.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_customers",
            "description": "List customers, optionally filtered by name or status.",
            "parameters": {
                "type": "object",
                "properties": {
                    "search": {"type": "string", "description": "Filter by name/email/phone."},
                    "active_only": {"type": "boolean", "default": True},
                    "limit": {"type": "integer", "default": 20},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_customer",
            "description": "Create a new customer record.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "customer_type": {"type": "string", "enum": ["company", "individual"], "default": "company"},
                    "email": {"type": "string"},
                    "phone": {"type": "string"},
                    "address": {"type": "string"},
                    "city": {"type": "string"},
                    "country": {"type": "string"},
                    "credit_limit": {"type": "number", "default": 0},
                    "payment_terms_days": {"type": "integer", "default": 30},
                    "notes": {"type": "string"},
                },
                "required": ["name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_products",
            "description": "List products/inventory items, optionally filtered by name/sku.",
            "parameters": {
                "type": "object",
                "properties": {
                    "search": {"type": "string"},
                    "active_only": {"type": "boolean", "default": True},
                    "limit": {"type": "integer", "default": 20},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_product",
            "description": "Create a new product.",
            "parameters": {
                "type": "object",
                "properties": {
                    "sku": {"type": "string"},
                    "name": {"type": "string"},
                    "product_type": {"type": "string", "enum": ["goods", "service"], "default": "goods"},
                    "unit": {"type": "string", "default": "pcs"},
                    "cost_price": {"type": "number", "default": 0},
                    "sale_price": {"type": "number", "default": 0},
                    "tax_rate": {"type": "number", "default": 0},
                    "reorder_level": {"type": "number", "default": 0},
                    "description": {"type": "string"},
                },
                "required": ["sku", "name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_invoices",
            "description": "List sales invoices, optionally filtered by status.",
            "parameters": {
                "type": "object",
                "properties": {
                    "status": {"type": "string", "description": "draft, posted, partial, paid, overdue, cancelled."},
                    "limit": {"type": "integer", "default": 20},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_invoice",
            "description": "Create a draft sales invoice for a customer with line items.",
            "parameters": {
                "type": "object",
                "properties": {
                    "customer_id": {"type": "integer"},
                    "customer_name": {"type": "string", "description": "Customer name if no id."},
                    "items": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "description": {"type": "string"},
                                "quantity": {"type": "number", "default": 1},
                                "unit_price": {"type": "number", "default": 0},
                                "tax_rate": {"type": "number", "default": 0},
                                "product_id": {"type": "integer"},
                            },
                            "required": ["description"],
                        },
                    },
                    "notes": {"type": "string"},
                },
                "required": ["items"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "post_invoice",
            "description": "Post a draft invoice (makes it official and creates accounting entries).",
            "parameters": {
                "type": "object",
                "properties": {"invoice_id": {"type": "integer"}},
                "required": ["invoice_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_employees",
            "description": "List employees, optionally filtered by status/department.",
            "parameters": {
                "type": "object",
                "properties": {
                    "status": {"type": "string", "description": "active, inactive, etc."},
                    "limit": {"type": "integer", "default": 20},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_tickets",
            "description": "List helpdesk tickets, optionally filtered by status.",
            "parameters": {
                "type": "object",
                "properties": {
                    "status": {"type": "string"},
                    "limit": {"type": "integer", "default": 20},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_ticket",
            "description": "Create a helpdesk ticket.",
            "parameters": {
                "type": "object",
                "properties": {
                    "subject": {"type": "string"},
                    "description": {"type": "string"},
                    "priority": {"type": "string", "enum": ["low", "medium", "high", "urgent"], "default": "medium"},
                    "customer_id": {"type": "integer", "description": "Customer to use as the ticket requester (sets requester name and email)."},
                },
                "required": ["subject"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_suppliers",
            "description": "List suppliers, optionally filtered by name.",
            "parameters": {
                "type": "object",
                "properties": {
                    "search": {"type": "string"},
                    "limit": {"type": "integer", "default": 20},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_supplier",
            "description": "Create a new supplier.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "email": {"type": "string"},
                    "phone": {"type": "string"},
                    "address": {"type": "string"},
                    "city": {"type": "string"},
                    "country": {"type": "string"},
                    "tax_id": {"type": "string"},
                    "notes": {"type": "string"},
                },
                "required": ["name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_purchase_orders",
            "description": "List purchase orders, optionally filtered by status.",
            "parameters": {
                "type": "object",
                "properties": {
                    "status": {"type": "string"},
                    "limit": {"type": "integer", "default": 20},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_report",
            "description": "Run a standard ERP report and return its summary.",
            "parameters": {
                "type": "object",
                "properties": {
                    "report_type": {"type": "string", "description": "e.g. sales_summary, inventory_valuation, trial_balance, payroll_summary, hr_headcount, ticket_summary."},
                },
                "required": ["report_type"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_leads",
            "description": "List CRM leads, optionally filtered by status.",
            "parameters": {
                "type": "object",
                "properties": {
                    "status": {"type": "string"},
                    "limit": {"type": "integer", "default": 20},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_lead",
            "description": "Create a CRM lead.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Lead name or title."},
                    "company_name": {"type": "string"},
                    "email": {"type": "string"},
                    "phone": {"type": "string"},
                    "source": {"type": "string"},
                    "notes": {"type": "string"},
                },
                "required": ["name"],
            },
        },
    },
]


# ---------------------------------------------------------------- executors ----
def execute_tool(name: str, company, user, params: dict) -> dict:
    """Dispatch a tool call to its executor."""
    params = params or {}
    executors = {
        "search_records": _exec_search_records,
        "get_dashboard_metrics": _exec_dashboard_metrics,
        "list_customers": _exec_list_customers,
        "create_customer": _exec_create_customer,
        "list_products": _exec_list_products,
        "create_product": _exec_create_product,
        "list_invoices": _exec_list_invoices,
        "create_invoice": _exec_create_invoice,
        "post_invoice": _exec_post_invoice,
        "list_employees": _exec_list_employees,
        "list_tickets": _exec_list_tickets,
        "create_ticket": _exec_create_ticket,
        "list_suppliers": _exec_list_suppliers,
        "create_supplier": _exec_create_supplier,
        "list_purchase_orders": _exec_list_purchase_orders,
        "run_report": _exec_run_report,
        "list_leads": _exec_list_leads,
        "create_lead": _exec_create_lead,
    }
    fn = executors.get(name)
    if fn is None:
        return _err(f"Unknown tool: {name}")
    try:
        return fn(company, user, params)
    except Exception as exc:  # noqa: BLE001
        return _err(str(exc))


def _exec_search_records(company, user, params):
    from apps.core.search import global_search

    query = (params.get("query") or "").strip()
    if not query:
        return _err("query is required")
    limit = int(params.get("limit", 5))
    groups = global_search(query, company, limit_per_model=limit, user=user)
    return _ok({"groups": groups})


def _exec_dashboard_metrics(company, user, params):
    if not _check_perm(user, "analytics.view"):
        return _err("Permission denied: analytics.view")
    from apps.analytics import services as analytics_services

    return _ok(analytics_services.dashboard_metrics(company))


def _exec_list_customers(company, user, params):
    if not _check_perm(user, "customers.view"):
        return _err("Permission denied: customers.view")
    from django.db.models import Q

    from apps.customers.models import Customer

    qs = Customer.all_objects.filter(company=company)
    if params.get("active_only", True):
        qs = qs.filter(is_active=True)
    search = (params.get("search") or "").strip()
    if search:
        qs = qs.filter(Q(name__icontains=search) | Q(email__icontains=search) | Q(phone__icontains=search))
    limit = int(params.get("limit", 20))
    rows = []
    for c in qs[:limit]:
        rows.append({
            "id": c.pk,
            "name": c.name,
            "type": c.customer_type,
            "email": c.email,
            "phone": c.phone,
            "city": c.city,
            "country": c.country,
            "credit_limit": _ser(c.credit_limit),
            "is_active": c.is_active,
        })
    return _ok({"count": qs.count(), "items": rows})


def _exec_create_customer(company, user, params):
    if not _check_perm(user, "customers.create"):
        return _err("Permission denied: customers.create")
    from apps.customers.models import Customer

    name = (params.get("name") or "").strip()
    if not name:
        return _err("name is required")
    obj = Customer.all_objects.create(
        company=company,
        created_by=user,
        name=name,
        customer_type=params.get("customer_type", "company"),
        email=params.get("email", "") or "",
        phone=params.get("phone", "") or "",
        address=params.get("address", "") or "",
        city=params.get("city", "") or "",
        country=params.get("country", "") or "",
        credit_limit=params.get("credit_limit", 0) or 0,
        payment_terms_days=params.get("payment_terms_days", 30) or 30,
        notes=params.get("notes", "") or "",
    )
    _audit(
        company, user, "create_customer", obj, "create", _audit_params(params),
        {"name": obj.name, "email": obj.email, "phone": obj.phone, "city": obj.city, "country": obj.country},
    )
    return _ok({"id": obj.pk, "name": obj.name})


def _exec_list_products(company, user, params):
    if not _check_perm(user, "inventory.view"):
        return _err("Permission denied: inventory.view")
    from django.db.models import Q

    from apps.inventory.models import Product

    qs = Product.all_objects.filter(company=company)
    if params.get("active_only", True):
        qs = qs.filter(is_active=True)
    search = (params.get("search") or "").strip()
    if search:
        qs = qs.filter(Q(name__icontains=search) | Q(sku__icontains=search))
    limit = int(params.get("limit", 20))
    rows = []
    for p in qs[:limit]:
        rows.append({
            "id": p.pk,
            "sku": p.sku,
            "name": p.name,
            "type": p.product_type,
            "unit": p.unit,
            "cost_price": _ser(p.cost_price),
            "sale_price": _ser(p.sale_price),
            "tax_rate": _ser(p.tax_rate),
            "reorder_level": _ser(p.reorder_level),
            "in_stock": _ser(p.in_stock),
            "is_active": p.is_active,
        })
    return _ok({"count": qs.count(), "items": rows})


def _exec_create_product(company, user, params):
    if not _check_perm(user, "inventory.create"):
        return _err("Permission denied: inventory.create")
    from apps.inventory.models import Product

    sku = (params.get("sku") or "").strip()
    name = (params.get("name") or "").strip()
    if not sku or not name:
        return _err("sku and name are required")
    obj = Product.all_objects.create(
        company=company,
        created_by=user,
        sku=sku,
        name=name,
        product_type=params.get("product_type", "goods"),
        unit=params.get("unit", "pcs") or "pcs",
        cost_price=params.get("cost_price", 0) or 0,
        sale_price=params.get("sale_price", 0) or 0,
        tax_rate=params.get("tax_rate", 0) or 0,
        reorder_level=params.get("reorder_level", 0) or 0,
        description=params.get("description", "") or "",
    )
    _audit(
        company, user, "create_product", obj, "create", _audit_params(params),
        {"sku": obj.sku, "name": obj.name, "product_type": obj.product_type, "unit": obj.unit},
    )
    return _ok({"id": obj.pk, "sku": obj.sku, "name": obj.name})


def _exec_list_invoices(company, user, params):
    if not _check_perm(user, "sales.view"):
        return _err("Permission denied: sales.view")
    from apps.sales.models import SalesInvoice

    qs = SalesInvoice.all_objects.filter(company=company)
    status = (params.get("status") or "").strip()
    if status:
        qs = qs.filter(status=status)
    limit = int(params.get("limit", 20))
    rows = []
    for inv in qs[:limit]:
        rows.append({
            "id": inv.pk,
            "number": inv.number,
            "customer": str(inv.customer) if inv.customer else "Walk-in",
            "invoice_date": _ser(inv.invoice_date),
            "status": inv.status,
            "total": _ser(inv.total),
            "amount_paid": _ser(inv.amount_paid),
            "balance_due": _ser(inv.balance_due),
        })
    return _ok({"count": qs.count(), "items": rows})


def _exec_create_invoice(company, user, params):
    if not _check_perm(user, "sales.create"):
        return _err("Permission denied: sales.create")
    from decimal import Decimal

    from apps.customers.models import Customer
    from apps.sales.models import SalesInvoice, SalesInvoiceItem
    from apps.sales import services as sales_services

    items = params.get("items") or []
    if not items:
        return _err("items are required")

    customer = None
    if params.get("customer_id"):
        customer = Customer.all_objects.filter(company=company, pk=params["customer_id"]).first()
    elif params.get("customer_name"):
        customer = Customer.all_objects.filter(company=company, name__iexact=params["customer_name"]).first()

    invoice = SalesInvoice.all_objects.create(
        company=company,
        created_by=user,
        customer=customer,
        notes=params.get("notes", "") or "",
    )
    for it in items:
        product = None
        if it.get("product_id"):
            from apps.inventory.models import Product

            product = Product.all_objects.filter(company=company, pk=it["product_id"]).first()
        SalesInvoiceItem.all_objects.create(
            company=company,
            invoice=invoice,
            product=product,
            description=it.get("description", "") or (product.name if product else ""),
            quantity=it.get("quantity", 1) or 1,
            unit_price=it.get("unit_price", 0) or (product.sale_price if product else 0),
            tax_rate=it.get("tax_rate", 0) or (product.tax_rate if product else 0),
        )
    try:
        sales_services.recalc_sales_invoice(invoice)
    except Exception:  # noqa: BLE001
        pass
    _audit(
        company, user, "create_invoice", invoice, "create", _audit_params(params),
        {"number": invoice.number, "customer": invoice.customer_name, "status": invoice.status, "total": _ser(invoice.total)},
    )
    return _ok({"id": invoice.pk, "number": invoice.number, "status": invoice.status, "total": _ser(invoice.total)})


def _exec_post_invoice(company, user, params):
    if not _check_perm(user, "sales.update"):
        return _err("Permission denied: sales.update")
    from apps.sales.models import SalesInvoice
    from apps.sales import services as sales_services

    invoice = SalesInvoice.all_objects.filter(company=company, pk=params.get("invoice_id")).first()
    if not invoice:
        return _err("Invoice not found")
    try:
        sales_services.post_sales_invoice(invoice, user=user)
    except Exception as exc:  # noqa: BLE001
        return _err(str(exc))
    _audit(
        company, user, "post_invoice", invoice, "post", _audit_params(params),
        {"number": invoice.number, "status": invoice.status, "total": _ser(invoice.total)},
    )
    return _ok({"id": invoice.pk, "number": invoice.number, "status": invoice.status})


def _exec_list_employees(company, user, params):
    if not _check_perm(user, "hr.view"):
        return _err("Permission denied: hr.view")
    from apps.hr.models import Employee

    qs = Employee.all_objects.filter(company=company)
    status = (params.get("status") or "").strip()
    if status:
        qs = qs.filter(status=status)
    limit = int(params.get("limit", 20))
    rows = []
    for e in qs[:limit]:
        rows.append({
            "id": e.pk,
            "name": str(e),
            "department": getattr(e, "department", None) and str(e.department) or "",
            "status": e.status,
            "employment_type": getattr(e, "employment_type", ""),
        })
    return _ok({"count": qs.count(), "items": rows})


def _exec_list_tickets(company, user, params):
    if not _check_perm(user, "helpdesk.view"):
        return _err("Permission denied: helpdesk.view")
    from apps.helpdesk.models import Ticket

    qs = Ticket.all_objects.filter(company=company)
    status = (params.get("status") or "").strip()
    if status:
        qs = qs.filter(status=status)
    limit = int(params.get("limit", 20))
    rows = []
    for t in qs[:limit]:
        rows.append({
            "id": t.pk,
            "number": getattr(t, "number", ""),
            "subject": getattr(t, "subject", str(t)),
            "status": t.status,
            "priority": getattr(t, "priority", ""),
        })
    return _ok({"count": qs.count(), "items": rows})


def _exec_create_ticket(company, user, params):
    if not _check_perm(user, "helpdesk.create"):
        return _err("Permission denied: helpdesk.create")
    from apps.customers.models import Customer
    from apps.helpdesk.models import Ticket

    subject = (params.get("subject") or "").strip()
    if not subject:
        return _err("subject is required")
    customer = None
    if params.get("customer_id"):
        customer = Customer.all_objects.filter(company=company, pk=params["customer_id"]).first()
    obj = Ticket.all_objects.create(
        company=company,
        created_by=user,
        subject=subject,
        description=params.get("description", "") or "",
        priority=params.get("priority", "medium"),
        requester_name=customer.name if customer else (params.get("requester_name", "") or ""),
        requester_email=(customer.email or "") if customer else (params.get("requester_email", "") or ""),
    )
    _audit(
        company, user, "create_ticket", obj, "create", _audit_params(params),
        {"number": obj.number, "subject": obj.subject, "priority": obj.priority, "status": obj.status},
    )
    return _ok({"id": obj.pk, "subject": obj.subject})


def _exec_list_suppliers(company, user, params):
    if not _check_perm(user, "suppliers.view"):
        return _err("Permission denied: suppliers.view")
    from django.db.models import Q

    from apps.suppliers.models import Supplier

    qs = Supplier.all_objects.filter(company=company)
    search = (params.get("search") or "").strip()
    if search:
        qs = qs.filter(Q(name__icontains=search) | Q(email__icontains=search))
    limit = int(params.get("limit", 20))
    rows = []
    for s in qs[:limit]:
        rows.append({
            "id": s.pk,
            "name": s.name,
            "email": getattr(s, "email", ""),
            "phone": getattr(s, "phone", ""),
            "city": getattr(s, "city", ""),
            "country": getattr(s, "country", ""),
            "is_active": getattr(s, "is_active", True),
        })
    return _ok({"count": qs.count(), "items": rows})


def _exec_create_supplier(company, user, params):
    if not _check_perm(user, "suppliers.create"):
        return _err("Permission denied: suppliers.create")
    from apps.suppliers.models import Supplier

    name = (params.get("name") or "").strip()
    if not name:
        return _err("name is required")
    obj = Supplier.all_objects.create(
        company=company,
        created_by=user,
        name=name,
        email=params.get("email", "") or "",
        phone=params.get("phone", "") or "",
        address=params.get("address", "") or "",
        city=params.get("city", "") or "",
        country=params.get("country", "") or "",
        tax_id=params.get("tax_id", "") or "",
        notes=params.get("notes", "") or "",
    )
    _audit(
        company, user, "create_supplier", obj, "create", _audit_params(params),
        {"name": obj.name, "email": obj.email, "phone": obj.phone, "city": obj.city, "country": obj.country},
    )
    return _ok({"id": obj.pk, "name": obj.name})


def _exec_list_purchase_orders(company, user, params):
    if not _check_perm(user, "procurement.view"):
        return _err("Permission denied: procurement.view")
    from apps.procurement.models import PurchaseOrder

    qs = PurchaseOrder.all_objects.filter(company=company)
    status = (params.get("status") or "").strip()
    if status:
        qs = qs.filter(status=status)
    limit = int(params.get("limit", 20))
    rows = []
    for po in qs[:limit]:
        rows.append({
            "id": po.pk,
            "number": getattr(po, "number", ""),
            "supplier": str(getattr(po, "supplier", "")),
            "status": po.status,
            "total": _ser(getattr(po, "total", 0)),
        })
    return _ok({"count": qs.count(), "items": rows})


def _exec_run_report(company, user, params):
    if not _check_perm(user, "reports.view"):
        return _err("Permission denied: reports.view")
    from apps.reports.services import build_report
    from apps.analytics import services as analytics_services

    report_type = (params.get("report_type") or "").strip()
    if not report_type:
        return _err("report_type is required")
    try:
        report = build_report(company, report_type)
    except Exception as exc:  # noqa: BLE001
        return _err(str(exc))
    summary = analytics_services.summarize_report(company, report)
    return _ok({"title": report.get("title"), "rows": len(report.get("rows", [])), "summary": summary})


def _exec_list_leads(company, user, params):
    if not _check_perm(user, "crm.view"):
        return _err("Permission denied: crm.view")
    from apps.crm.models import Lead

    qs = Lead.all_objects.filter(company=company)
    status = (params.get("status") or "").strip()
    if status:
        qs = qs.filter(status=status)
    limit = int(params.get("limit", 20))
    rows = []
    for lead in qs[:limit]:
        rows.append({
            "id": lead.pk,
            "name": lead.name,
            "company_name": lead.company_name,
            "status": lead.status,
            "email": lead.email,
        })
    return _ok({"count": qs.count(), "items": rows})


def _exec_create_lead(company, user, params):
    if not _check_perm(user, "crm.create"):
        return _err("Permission denied: crm.create")
    from apps.crm.models import Lead

    name = (params.get("name") or params.get("title") or "").strip()
    if not name:
        return _err("name is required")
    obj = Lead.all_objects.create(
        company=company,
        created_by=user,
        name=name,
        company_name=params.get("company_name", "") or "",
        email=params.get("email", "") or "",
        phone=params.get("phone", "") or "",
        source=params.get("source", "") or "",
        notes=params.get("notes", "") or "",
    )
    _audit(
        company, user, "create_lead", obj, "create", _audit_params(params),
        {"name": obj.name, "company_name": obj.company_name, "email": obj.email, "source": obj.source},
    )
    return _ok({"id": obj.pk, "name": obj.name})
