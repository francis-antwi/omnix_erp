"""Generic batch upload for every registered CRUD module (CSV or Excel .xlsx).

The upload runs in two steps: validate every row and show a preview with the
problems, then save the rows only when no row has an error.
"""

import csv
import io
from datetime import date, datetime

from django import forms as django_forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import FieldDoesNotExist, PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.db.models.fields.files import FileField
from django.forms import modelform_factory
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse

from .exceptions import ERPError
from .models import TenantModel
from .permissions import user_has_perm
from .registry import Module, module_fields

MAX_ROWS = 2000
MAX_BYTES = 5 * 1024 * 1024
TRUE_VALUES = {"1", "yes", "y", "true", "on"}
FALSE_VALUES = {"0", "no", "n", "false", "off"}
NATURAL_KEYS = ("code", "sku", "number", "employee_number", "employee_id", "email", "username", "name", "title")
AMBIGUOUS = object()


class ImportFileError(Exception):
    """The file itself cannot be read or lacks required columns."""


class ImportErrors(Exception):
    """Raised when apply is called on rows that have errors."""

    def __init__(self, message, result=None):
        super().__init__(message)
        self.result = result


def _norm(value: str) -> str:
    return (value or "").strip().lower().replace("-", "_").replace(" ", "_")


def _model_field(model, name):
    try:
        return model._meta.get_field(name)
    except FieldDoesNotExist:
        return None


def build_form_class(module: Module):
    """Return the form class used for one imported row."""
    if module.form_class is not None:
        return module.form_class
    return modelform_factory(module.model, fields=module_fields(module))


def _make_form(form_class, request, data=None):
    kwargs = {}
    if getattr(form_class, "accepts_request", False):
        kwargs["request"] = request
    if data is not None:
        kwargs["data"] = data
    return form_class(**kwargs)


def _scope_form(form, company) -> None:
    """Restrict relation fields of a bound form to the active company."""
    if company is None:
        return
    for field in form.fields.values():
        queryset = getattr(field, "queryset", None)
        if queryset is None:
            continue
        model = getattr(queryset, "model", None)
        if model is None:
            continue
        if any(f.name == "company" for f in model._meta.fields):
            field.queryset = queryset.filter(company=company)


def _cell_to_text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d") if value.time() == datetime.min.time() else value.strftime("%Y-%m-%d %H:%M")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def decode_upload(uploaded) -> str:
    """Read an uploaded CSV or .xlsx file and return CSV text."""
    data = uploaded.read()
    if not data:
        raise ImportFileError("The file is empty.")
    if len(data) > MAX_BYTES:
        raise ImportFileError("The file is larger than 5 MB. Split it into smaller files.")
    name = (getattr(uploaded, "name", "") or "").lower()
    if name.endswith(".xls"):
        raise ImportFileError("Old .xls files are not supported. Save the file as .xlsx or CSV.")
    if name.endswith(".xlsx"):
        try:
            from openpyxl import load_workbook
        except ImportError:  # pragma: no cover - openpyxl is a runtime dependency
            raise ImportFileError("Excel upload needs the openpyxl package.")
        try:
            workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        except Exception:
            raise ImportFileError("The Excel file cannot be read. Check that it is a valid .xlsx file.")
        try:
            sheet = workbook.active
            buffer = io.StringIO()
            writer = csv.writer(buffer)
            for row in sheet.iter_rows(values_only=True):
                if row is None:
                    continue
                writer.writerow([_cell_to_text(value) for value in row])
            return buffer.getvalue()
        finally:
            workbook.close()
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ImportFileError("The file must be UTF-8 CSV text or an .xlsx file.")


def _columns(module: Module, form) -> list[dict]:
    """Describe the importable columns (form fields minus upload fields)."""
    columns = []
    export_aliases = {}
    for name, label in module.columns:
        if "." not in str(name):
            export_aliases.setdefault(str(name), set()).add(_norm(str(label)))
    model = module.model
    for name, field in form.fields.items():
        if field.disabled:
            continue
        model_field = _model_field(model, name)
        if model_field is not None and isinstance(model_field, FileField):
            continue  # files cannot be sent in a spreadsheet cell
        label = str(field.label or name)
        aliases = {_norm(name), _norm(label)}
        if model_field is not None:
            aliases.add(_norm(str(model_field.verbose_name)))
        aliases.update(export_aliases.get(name, set()))
        optional = field.initial not in (None, "")
        if model_field is not None and (model_field.has_default() or model_field.blank or model_field.null):
            optional = True
        required = bool(field.required) and not optional
        columns.append({"name": name, "label": label, "field": field, "required": required, "aliases": aliases})
    return columns


def import_supported(module: Module) -> bool:
    """Return True when the module can be filled from a CSV/Excel file."""
    if module.read_only:
        return False
    try:
        form_class = build_form_class(module)
        form = _make_form(form_class, None)
    except Exception:
        return False
    if not form.fields:
        return False
    for name, field in form.fields.items():
        model_field = _model_field(module.model, name)
        if model_field is not None and isinstance(model_field, FileField) and field.required:
            return False
    return True


def import_url_for(module: Module) -> str:
    """Return the import page URL for a module, or an empty string."""
    if module.import_url_name:
        try:
            return reverse(module.import_url_name)
        except Exception:
            return ""
    if module.read_only or not import_supported(module):
        return ""
    try:
        return reverse(f"{module.app_label}_{module.slug}_import")
    except Exception:
        return ""


def _parse_rows(text: str, columns: list[dict]) -> list[tuple[int, dict, bool]]:
    """Return (line number, values by field name, extra cells flag) for each data row."""
    text = (text or "").lstrip("\ufeff")
    raw_bytes = len(text.encode("utf-8"))
    if raw_bytes > MAX_BYTES:
        raise ImportFileError("The file is larger than 5 MB. Split it into smaller files.")
    non_empty = [line for line in text.splitlines() if line.strip()]
    if not non_empty:
        raise ImportFileError("The file has no rows.")
    counts = {delimiter: non_empty[0].count(delimiter) for delimiter in (",", ";", "\t")}
    delimiter = max(counts, key=counts.get)
    if not counts[delimiter]:
        delimiter = ","
    by_name = {col["name"]: col for col in columns}
    alias_map = {}
    for col in columns:
        for alias in col["aliases"]:
            alias_map.setdefault(alias, col["name"])
    header = None
    rows = []
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    for cells in reader:
        line_no = reader.line_num
        if not any((cell or "").strip() for cell in cells):
            continue
        if header is None:
            header = []
            for cell in cells:
                key = alias_map.get(_norm(cell))
                if key is None:
                    header.append(None)
                    continue
                if key in header:
                    raise ImportFileError(f"Column {by_name[key]['label']} appears more than once in the header row.")
                header.append(key)
            missing = [col["label"] for col in columns if col["required"] and col["name"] not in header]
            if missing:
                raise ImportFileError("Missing required column(s): " + ", ".join(missing) + ".")
            continue
        extra = any((cell or "").strip() for cell in cells[len(header):])
        data = {}
        for index, key in enumerate(header):
            if key and index < len(cells):
                data[key] = (cells[index] or "").strip()
        rows.append((line_no, data, extra))
    if header is None:
        raise ImportFileError("The file has no header row.")
    if not rows:
        raise ImportFileError("The file has a header row but no data rows.")
    if len(rows) > MAX_ROWS:
        raise ImportFileError(f"The file has more than {MAX_ROWS} data rows. Split it into smaller files.")
    return rows


def _default_cell(field, model, name):
    """Return the default form value for an empty cell, or None when there is none."""
    initial = field.initial
    if initial not in (None, "") and not callable(initial):
        return _cell_to_text(initial)
    model_field = _model_field(model, name)
    if model_field is not None and getattr(model_field, "has_default", lambda: False)():
        try:
            default = model_field.get_default()
        except Exception:
            return None
        if default is not None and default != "":
            return _cell_to_text(default)
    return None


def _parse_bool(raw: str):
    value = raw.strip().lower()
    if value in TRUE_VALUES:
        return True, None
    if value in FALSE_VALUES:
        return False, None
    return None, "must be yes or no."


def _match_choice(field, raw: str):
    value = raw.strip()
    lowered = value.lower()
    for choice_value, choice_label in field.choices:
        if str(choice_value) == "":
            continue
        if str(choice_value).lower() == lowered or str(choice_label).lower() == lowered or _norm(str(choice_label)) == _norm(value):
            return choice_value
    return value


def _build_relation_lookup(queryset):
    """Map text (name, code, ID, display text) to one related record."""
    lookup = {}
    for obj in queryset[:5000]:
        texts = [str(obj)]
        for key in NATURAL_KEYS:
            value = getattr(obj, key, None)
            if callable(value):
                continue
            if value not in (None, ""):
                texts.append(str(value))
        for attr in ("get_full_name", "full_name"):
            getter = getattr(obj, attr, None)
            if callable(getter):
                try:
                    full = getter()
                except Exception:
                    full = ""
                if full:
                    texts.append(str(full))
        for text in texts:
            key = (text or "").strip().lower()
            if not key:
                continue
            if key in lookup and lookup[key] is not obj:
                lookup[key] = AMBIGUOUS
            elif key not in lookup:
                lookup[key] = obj
    return lookup


def _resolve_relation(field, raw: str, company, cache: dict):
    """Return (object, error message) for a linked record cell."""
    queryset = field.queryset
    model = queryset.model
    scope_key = (model, getattr(company, "pk", None))
    if scope_key not in cache:
        scoped = queryset
        if any(f.name == "company" for f in model._meta.fields) and company is not None:
            scoped = scoped.filter(company=company)
        cache[scope_key] = _build_relation_lookup(scoped)
    value = raw.strip()
    if value.isdigit():
        scoped = queryset
        if any(f.name == "company" for f in model._meta.fields) and company is not None:
            scoped = scoped.filter(company=company)
        found = scoped.filter(pk=int(value)).first()
        if found is not None:
            return found, None
    found = cache[scope_key].get(value.lower())
    if found is AMBIGUOUS:
        return None, f"matches more than one {str(field.label).lower()}. Type the numeric ID instead."
    if found is None:
        return None, f"No {str(field.label).lower()} matches '{value}'. Type the record name, code or ID."
    return found, None


def _actor(request):
    user = getattr(request, "user", None)
    return user if (user is not None and getattr(user, "is_authenticated", False)) else None


def _form_error_list(form) -> list[str]:
    errors = []
    model = getattr(form, "_meta", None)
    model = getattr(model, "model", None)
    for name, items in form.errors.items():
        if name == "__all__":
            label = ""
        else:
            field = form.fields.get(name)
            label = str(field.label) if field is not None and field.label else ""
            if not label and model is not None:
                model_field = _model_field(model, name)
                label = str(model_field.verbose_name) if model_field is not None else name
        for item in items:
            text = str(item)
            errors.append(f"{label}: {text}" if label and not text.lower().startswith(label.lower()) else text)
    return errors


def _validation_error_list(exc, model) -> list[str]:
    errors = []
    if hasattr(exc, "message_dict"):
        for name, items in exc.message_dict.items():
            model_field = _model_field(model, name) if name != "__all__" else None
            label = str(model_field.verbose_name) if model_field is not None else ""
            for item in items:
                errors.append(f"{label}: {item}" if label else str(item))
    else:
        errors.extend(str(item) for item in exc.messages)
    return errors


def validate_text(module: Module, company, text: str, request=None) -> dict:
    """Check every row of a CSV/Excel file. Nothing is saved."""
    form_class = build_form_class(module)
    base_form = _make_form(form_class, request)
    columns = _columns(module, base_form)
    rows = _parse_rows(text, columns)
    relation_cache = {}
    results = []
    for line_no, data, extra in rows:
        errors = []
        if extra:
            errors.append("This row has more values than the header row.")
        form_data = {}
        for col in columns:
            name = col["name"]
            field = col["field"]
            raw = (data.get(name) or "").strip()
            if raw == "":
                default = _default_cell(field, module.model, name)
                form_data[name] = default if default is not None else ""
                continue
            if isinstance(field, django_forms.ModelChoiceField):
                obj, error = _resolve_relation(field, raw, company, relation_cache)
                if error:
                    errors.append(f"{col['label']}: {error}")
                    form_data[name] = ""
                else:
                    form_data[name] = obj.pk
            elif isinstance(field, django_forms.ChoiceField):
                form_data[name] = _match_choice(field, raw)
            elif isinstance(field, django_forms.BooleanField):
                value, error = _parse_bool(raw)
                if error:
                    errors.append(f"{col['label']} {error}")
                    form_data[name] = ""
                else:
                    form_data[name] = "True" if value else "False"
            else:
                form_data[name] = raw
        if not errors:
            form = _make_form(form_class, request, form_data)
            _scope_form(form, company)
            if form.is_valid():
                obj = form.save(commit=False)
                if isinstance(obj, TenantModel):
                    if company is None:
                        errors.append("No active company. Select a company before importing.")
                    obj.company = company
                    obj.created_by = _actor(request)
                if not errors:
                    try:
                        obj.validate_unique()
                        obj.clean()
                    except ValidationError as exc:
                        errors.extend(_validation_error_list(exc, module.model))
            else:
                errors.extend(_form_error_list(form))
        if errors:
            action, label, detail = "error", "Error", "Not saved."
        else:
            action, label, detail = "create", "New", f"New {module.label.lower()}."
        results.append(
            {
                "line": line_no,
                "action": action,
                "action_label": label,
                "errors": errors,
                "detail": detail,
                "values": [(data.get(col["name"]) or "") for col in columns],
                "payload": form_data,
            }
        )
    error_count = sum(1 for row in results if row["errors"])
    return {
        "module": module,
        "columns": columns,
        "rows": results,
        "error_count": error_count,
        "can_import": error_count == 0,
    }


def _save_row(module: Module, company, request, payload: dict):
    form_class = build_form_class(module)
    form = _make_form(form_class, request, payload)
    _scope_form(form, company)
    if not form.is_valid():
        raise ERPError("; ".join(_form_error_list(form)))
    if module.create_service is not None:
        return module.create_service(form, request)
    obj = form.save(commit=False)
    if isinstance(obj, TenantModel):
        obj.company = company
        obj.created_by = _actor(request)
    obj.save()
    form.save_m2m()
    return obj


@transaction.atomic
def apply_text(module: Module, company, user, text: str, request=None) -> dict:
    """Save every checked row. Refuses files with row errors."""
    result = validate_text(module, company, text, request=request)
    if not result["can_import"]:
        raise ImportErrors("The file has errors. Fix them before saving.", result=result)
    created = 0
    failures = []
    for row in result["rows"]:
        try:
            with transaction.atomic():
                saved = _save_row(module, company, request, row["payload"])
            if saved is not None and getattr(saved, "pk", None) is None:
                raise ERPError("The record was not saved.")
            created += 1
        except (ERPError, ValidationError, IntegrityError, ValueError) as exc:
            if isinstance(exc, ValidationError):
                message = "; ".join(_validation_error_list(exc, module.model))
            else:
                message = str(exc)
            failures.append({"line": row["line"], "message": message[:300] or "Not saved."})
    return {"created": created, "failed": len(failures), "rows": len(result["rows"]), "failures": failures}


def _page_columns(columns: list[dict]) -> list[tuple[str, str, bool]]:
    return [(col["name"], col["label"], col["required"]) for col in columns]


def _template_csv(columns: list[dict]) -> HttpResponse:
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="import-template.csv"'
    writer = csv.writer(response)
    writer.writerow([col["name"] for col in columns])
    return response


@login_required
def module_import_view(request, module: Module):
    """Preview and save a CSV or Excel batch upload for one module."""
    if not user_has_perm(request.user, f"{module.app_label}.create"):
        raise PermissionDenied("You do not have permission to import this module.")
    company = getattr(request, "company", None)
    form_class = build_form_class(module)
    columns = _columns(module, _make_form(form_class, request))
    list_url_name = f"{module.app_label}_{module.slug}_list"
    if request.method == "GET" and request.GET.get("template"):
        return _template_csv(columns)
    context = {
        "module": module,
        "title": f"Batch upload: {module.label}",
        "list_url_name": list_url_name,
        "list_label": f"{module.label} list",
        "columns": _page_columns(columns),
        "column_help": columns,
        "help": [
            "Upload a CSV or Excel (.xlsx) file. The first row must contain the column names.",
            "Column headers can be the field names shown below or their labels. Unknown columns are ignored.",
            "For linked records (for example customer, warehouse or role), type the record name, code or ID.",
            f"Each row adds one new {module.label.lower()}. Empty cells use the default value. At most {MAX_ROWS} rows per file.",
        ],
        "result": None,
        "csv_text": "",
    }
    if request.method != "POST":
        return render(request, "core/import.html", context)
    if company is None:
        messages.error(request, "No active company. Select a company before importing.")
        return render(request, "core/import.html", context)
    stage = request.POST.get("stage", "")
    if stage == "preview":
        upload = request.FILES.get("file")
        if upload is None:
            messages.error(request, "Choose a CSV or Excel file to check.")
            return render(request, "core/import.html", context)
        try:
            text = decode_upload(upload)
            result = validate_text(module, company, text, request=request)
        except ImportFileError as exc:
            messages.error(request, str(exc))
            return render(request, "core/import.html", context)
        context["csv_text"] = text
        context["result"] = result
        context["columns"] = [(col["name"], col["label"], col["required"]) for col in result["columns"]]
        return render(request, "core/import.html", context)
    if stage == "import":
        text = request.POST.get("csv_text", "")
        try:
            summary = apply_text(module, company, request.user, text, request=request)
        except ImportFileError as exc:
            messages.error(request, str(exc))
            return render(request, "core/import.html", context)
        except ImportErrors as exc:
            messages.error(request, str(exc))
            context["result"] = exc.result
            context["csv_text"] = text
            if exc.result:
                context["columns"] = [(col["name"], col["label"], col["required"]) for col in exc.result["columns"]]
            return render(request, "core/import.html", context)
        if summary["failed"]:
            detail = "; ".join(f"line {item['line']}: {item['message']}" for item in summary["failures"][:5])
            messages.error(request, f"{summary['created']} record(s) saved. {summary['failed']} row(s) failed: {detail}")
        if summary["created"]:
            messages.success(request, f"Imported {summary['created']} new {module.label.lower()} record(s).")
        return redirect(list_url_name)
    messages.error(request, "Unknown import step. Upload the file again.")
    return render(request, "core/import.html", context)
