"""Report builders and exporters (PDF, Excel, CSV) plus scheduled email delivery."""

from datetime import date
from decimal import Decimal

from django.conf import settings
from django.core.mail import EmailMessage
from django.utils import timezone

from apps.core.exceptions import BusinessRuleError
from apps.core.registry import get_modules, module_columns
from apps.core.utils import export_csv, export_excel, export_pdf

FORMAT_ALIASES = {"csv": "csv", "excel": "excel", "xlsx": "excel", "pdf": "pdf"}


def _sales_summary(company):
    from apps.sales.models import SalesInvoice

    invoices = SalesInvoice.all_objects.filter(company=company).select_related("customer").order_by("-invoice_date", "-id")[:2000]
    rows = [[inv.number, inv.customer_name, inv.invoice_date, inv.due_date or "", inv.get_status_display(), inv.total, inv.amount_paid, inv.balance_due] for inv in invoices]
    return "Sales summary", ["Number", "Customer", "Invoice date", "Due date", "Status", "Total", "Paid", "Balance"], rows


def _inventory_valuation(company):
    from apps.inventory.services import stock_valuation

    valuation = stock_valuation(company)
    rows = [[r["sku"], r["product"], r["warehouse"], r["quantity"], r["unit_cost"], r["value"]] for r in valuation["rows"]]
    rows.append(["", "TOTAL", "", "", "", valuation["total_value"]])
    return "Inventory valuation", ["SKU", "Product", "Warehouse", "Quantity", "Unit cost", "Value"], rows


def _trial_balance(company):
    from apps.accounting.services import trial_balance

    report = trial_balance(company)
    rows = [[r["code"], r["name"], r["type"], r["debit"], r["credit"]] for r in report["rows"]]
    rows.append(["", "TOTAL", "", report["total_debit"], report["total_credit"]])
    return "Trial balance", ["Code", "Account", "Type", "Debit", "Credit"], rows


def _payroll_summary(company):
    from apps.payroll.models import Payslip

    slips = Payslip.all_objects.filter(company=company).exclude(status="cancelled").select_related("employee").order_by("-period_end", "-id")[:2000]
    rows = [[s.number, s.employee.full_name, s.period_start, s.period_end, s.gross_salary, s.tax, s.total_deductions, s.net_salary, s.get_status_display()] for s in slips]
    return "Payroll summary", ["Number", "Employee", "Period start", "Period end", "Gross", "Tax", "Deductions", "Net", "Status"], rows


def _hr_headcount(company):
    from apps.hr.services import headcount_by_department

    rows = [[row["department"], row["count"]] for row in headcount_by_department(company)]
    rows.append(["TOTAL", sum(row["count"] for row in headcount_by_department(company))])
    return "HR headcount by department", ["Department", "Headcount"], rows


def _ticket_summary(company):
    from apps.helpdesk.models import Ticket

    tickets = Ticket.all_objects.filter(company=company).select_related("assigned_to").order_by("-created_at")[:2000]
    rows = [[t.number, t.subject, t.get_priority_display(), t.get_status_display(), (t.assigned_to.get_full_name() if t.assigned_to else ""), t.due_at or "", t.created_at.date()] for t in tickets]
    return "Helpdesk ticket summary", ["Number", "Subject", "Priority", "Status", "Assigned to", "Due at", "Created"], rows


REPORT_BUILDERS = {
    "sales_summary": _sales_summary,
    "inventory_valuation": _inventory_valuation,
    "trial_balance": _trial_balance,
    "payroll_summary": _payroll_summary,
    "hr_headcount": _hr_headcount,
    "ticket_summary": _ticket_summary,
}


def available_reports() -> list[tuple[str, str]]:
    """Return (key, label) pairs for every available report."""
    return [(key, key.replace("_", " ").title()) for key in REPORT_BUILDERS]


def build_report(company, report_type: str) -> dict:
    """Build a report: returns title, headers and rows."""
    builder = REPORT_BUILDERS.get(report_type)
    if builder is None:
        raise BusinessRuleError(f"Unknown report type: {report_type}")
    title, headers, rows = builder(company)
    return {"report_type": report_type, "title": title, "headers": headers, "rows": rows}


def _render(title: str, headers, rows, fmt: str, base_name: str, subtitle: str = ""):
    fmt = FORMAT_ALIASES.get((fmt or "").lower())
    if fmt is None:
        raise BusinessRuleError("Unsupported export format. Use csv, excel or pdf.")
    if fmt == "csv":
        return export_csv(f"{base_name}.csv", headers, rows)
    if fmt == "excel":
        return export_excel(f"{base_name}.xlsx", headers, rows, sheet_title=title[:31])
    return export_pdf(f"{base_name}.pdf", title, headers, rows, subtitle=subtitle)


def export_report(company, report_type: str, fmt: str = "pdf"):
    """Build and render a report as an HTTP download response."""
    report = build_report(company, report_type)
    base_name = f"{report_type}-{date.today().isoformat()}"
    subtitle = f"{company.name} - generated {timezone.now():%Y-%m-%d %H:%M} UTC"
    return _render(report["title"], report["headers"], report["rows"], fmt, base_name, subtitle)


def export_module(company, module, fmt: str = "csv"):
    """Export the records of a registered module (up to 5000 rows) as CSV, Excel or PDF."""
    columns = module_columns(module)
    model = module.model
    manager = getattr(model, "all_objects", model.objects)
    queryset = manager.filter(company=company).order_by("-id")[:5000] if any(f.name == "company" for f in model._meta.fields) else manager.all().order_by("-id")[:5000]
    headers = [label for _, label in columns]
    rows = []
    for obj in queryset:
        row = []
        for field_name, _ in columns:
            value = obj
            for part in str(field_name).split("."):
                value = getattr(value, part, None) if value is not None else None
                if callable(value):
                    try:
                        value = value()
                    except TypeError:
                        value = ""
            getter = getattr(obj, f"get_{field_name}_display", None) if "." not in str(field_name) else None
            if getter is not None:
                value = getter()
            if isinstance(value, Decimal):
                value = f"{value:.2f}"
            row.append("" if value is None else value)
        rows.append(row)
    title = f"{module.label} list"
    base_name = f"{module.app_label}-{module.slug}-{date.today().isoformat()}"
    return _render(title, headers, rows, fmt, base_name, f"{company.name} - generated {timezone.now():%Y-%m-%d %H:%M} UTC")


def find_module(app_label: str, slug: str):
    """Find a registered module by app label and slug."""
    for module in get_modules():
        if module.app_label == app_label and module.slug == slug:
            return module
    return None


def _attachment_name(response) -> str:
    disposition = response.get("Content-Disposition", "")
    if 'filename="' in disposition:
        return disposition.split('filename="', 1)[1].split('"', 1)[0]
    return "report.bin"


def run_schedule(schedule, force: bool = False):
    """Generate a scheduled report, email it to the recipients and advance next_run."""
    if not schedule.is_active and not force:
        raise BusinessRuleError("This report schedule is inactive.")
    recipients = schedule.recipient_list()
    if not recipients:
        raise BusinessRuleError("Add at least one recipient email address.")
    response = export_report(schedule.company, schedule.report_type, schedule.fmt)
    filename = _attachment_name(response)
    email = EmailMessage(
        subject=f"[{schedule.company.name}] {schedule.name}",
        body=f"Hello,\n\nAttached is the scheduled report '{schedule.name}' ({schedule.get_report_type_display()}).\n\nGenerated {timezone.now():%Y-%m-%d %H:%M} UTC.\n",
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=recipients,
    )
    email.attach(filename, response.content, response.get("Content-Type", "application/octet-stream"))
    email.send(fail_silently=False)
    schedule.last_run = timezone.now()
    schedule.advance_next_run()
    schedule.save(update_fields=["last_run", "next_run", "updated_at"])
    return schedule
