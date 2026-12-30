"""Web views for inventory: stock entries, list, labels, transfers and CSV imports."""

from datetime import date, timedelta
from decimal import Decimal

from django.contrib import messages
from django.db.models import DecimalField, ExpressionWrapper, F, Q, Sum
from django.db.models.functions import Coalesce
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.core.crud import ModuleDetailView, ModuleListView, style_form
from apps.core.exceptions import ERPError
from apps.core.permissions import require_perm
from apps.warehouse.models import Warehouse

from . import imports, services
from .forms import (
    ADJUST_REASONS,
    AddStockForm,
    AdjustStockForm,
    SetStockLevelForm,
    TransferStockForm,
    product_options,
)
from .models import Product, ProductCategory, StockItem, StockMove, StockTransfer

STOCK_SORT_FIELDS = {
    "product": "product__name",
    "sku": "product__sku",
    "warehouse": "warehouse__code",
    "batch": "batch_number",
    "quantity": "quantity",
    "cost": "unit_cost",
    "value": "stock_value",
    "expiry": "expiry_date",
}

MOVE_SORT_FIELDS = {
    "product": "product__name",
    "sku": "product__sku",
    "warehouse": "warehouse__code",
    "type": "move_type",
    "quantity": "quantity",
    "when": "moved_at",
    "reference": "reference",
}


def _sort_columns(sort, keys):
    """Return (field, descending) for a validated sort key."""
    raw = (sort or "").strip()
    descending = raw.startswith("-")
    key = raw.lstrip("-")
    if key in keys:
        return keys[key], descending
    return None, False


def _sort_links(request, columns, keys, sort):
    """Build sortable column headers that keep the current filters."""
    base = request.GET.copy()
    base.pop("page", None)
    active_field, descending = _sort_columns(sort, keys)
    links = []
    for key, label in columns:
        params = base.copy()
        field = keys.get(key)
        if field is None:
            links.append({"key": key, "label": label, "sortable": False, "active": False})
            continue
        is_active = active_field == field
        direction = "desc" if (is_active and descending) else "asc"
        params["sort"] = ("-" if direction == "desc" else "") + key
        links.append(
            {
                "key": key,
                "label": label,
                "sortable": True,
                "active": is_active,
                "direction": direction,
                "url": "?" + params.urlencode(),
            }
        )
    return links


class ProductListView(ModuleListView):
    """Product page with the stock total annotated per row."""

    def get_queryset(self):
        return (
            super()
            .get_queryset()
            .annotate(
                _in_stock=Coalesce(
                    Sum("stock_items__quantity"),
                    Decimal("0.00"),
                    output_field=DecimalField(max_digits=18, decimal_places=2),
                )
            )
            .order_by("name")
        )


class StockListView(ModuleListView):
    """Inventory page: filters, balances, reserved/available quantities and actions."""

    template_name = "inventory/stock_list.html"

    def get_queryset(self):
        company = getattr(self.request, "company", None)
        if company is None:
            return StockItem.all_objects.none()
        qs = StockItem.all_objects.filter(company=company).select_related("product", "warehouse", "product__category")
        qs = qs.annotate(
            stock_value=ExpressionWrapper(
                F("quantity") * F("unit_cost"),
                output_field=DecimalField(max_digits=18, decimal_places=2),
            )
        )
        get = self.request.GET
        query = (get.get("q") or "").strip()
        if query:
            qs = qs.filter(
                Q(product__name__icontains=query)
                | Q(product__sku__icontains=query)
                | Q(product__barcode__icontains=query)
                | Q(batch_number__icontains=query)
                | Q(warehouse__name__icontains=query)
                | Q(warehouse__code__icontains=query)
            )
        sku = (get.get("sku") or "").strip()
        if sku:
            qs = qs.filter(product__sku__icontains=sku)
        barcode = (get.get("barcode") or "").strip()
        if barcode:
            qs = qs.filter(product__barcode__icontains=barcode)
        warehouse = (get.get("warehouse") or "").strip()
        if warehouse.isdigit():
            qs = qs.filter(warehouse_id=int(warehouse))
        category = (get.get("category") or "").strip()
        if category.isdigit():
            qs = qs.filter(product__category_id=int(category))
        if (get.get("low") or "").strip().lower() in {"1", "true", "yes", "on"}:
            qs = qs.filter(product__reorder_level__gt=0, quantity__lte=F("product__reorder_level"))
        batch = (get.get("batch") or "").strip()
        if batch:
            qs = qs.filter(batch_number__icontains=batch)
        today = timezone.localdate()
        expiry = (get.get("expiry") or "").strip().lower()
        if expiry == "expired":
            qs = qs.filter(expiry_date__lt=today)
        elif expiry == "soon":
            qs = qs.filter(expiry_date__gte=today, expiry_date__lte=today + timedelta(days=30))
        elif expiry == "has":
            qs = qs.filter(expiry_date__isnull=False)
        elif expiry == "none":
            qs = qs.filter(expiry_date__isnull=True)
        expiry_before = (get.get("expiry_before") or "").strip()
        if expiry_before:
            try:
                qs = qs.filter(expiry_date__lte=date.fromisoformat(expiry_before))
            except ValueError:
                pass
        field, descending = _sort_columns(get.get("sort"), STOCK_SORT_FIELDS)
        if field:
            order = f"-{field}" if descending else field
            return qs.order_by(order, "pk")
        return qs.order_by("product__name", "warehouse__code", "batch_number", "pk")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        request = self.request
        company = getattr(request, "company", None)
        reservations = services.reserved_stock_map(company)
        today = timezone.localdate()
        soon = today + timedelta(days=30)
        for item in context["objects"]:
            reserved = Decimal(reservations.get((item.product_id, item.warehouse_id), 0) or 0)
            item.reserved_qty = reserved.quantize(Decimal("0.01"))
            item.available_qty = (item.quantity - item.reserved_qty).quantize(Decimal("0.01"))
            item.is_low = bool(item.product.reorder_level and item.quantity <= item.product.reorder_level)
            item.is_expired = bool(item.expiry_date and item.expiry_date < today)
            item.expiring_soon = bool(item.expiry_date and today <= item.expiry_date <= soon)
        get = request.GET
        sort = (get.get("sort") or "").strip()
        context["columns"] = _sort_links(
            request,
            [
                ("product", "Product"),
                ("sku", "SKU"),
                ("warehouse", "Warehouse"),
                ("batch", "Batch"),
                ("expiry", "Expiry"),
                ("quantity", "On hand"),
                ("reserved", "Reserved"),
                ("available", "Available"),
                ("cost", "Unit cost"),
                ("value", "Stock value"),
                ("actions", "Actions"),
            ],
            STOCK_SORT_FIELDS,
            sort,
        )
        context["filters"] = {
            "q": (get.get("q") or "").strip(),
            "sku": (get.get("sku") or "").strip(),
            "barcode": (get.get("barcode") or "").strip(),
            "warehouse": (get.get("warehouse") or "").strip(),
            "category": (get.get("category") or "").strip(),
            "low": (get.get("low") or "").strip(),
            "batch": (get.get("batch") or "").strip(),
            "expiry": (get.get("expiry") or "").strip(),
            "expiry_before": (get.get("expiry_before") or "").strip(),
            "sort": sort,
        }
        context["low_filter_on"] = context["filters"]["low"].lower() in {"1", "true", "yes", "on"}
        context["has_filters"] = any(
            context["filters"][key] for key in ("q", "sku", "barcode", "warehouse", "category", "low", "batch", "expiry", "expiry_before")
        )
        if company is not None:
            context["warehouses"] = Warehouse.all_objects.filter(company=company).order_by("name")
            context["categories"] = ProductCategory.all_objects.filter(company=company).order_by("name")
        else:
            context["warehouses"] = Warehouse.all_objects.none()
            context["categories"] = ProductCategory.all_objects.none()
        context["expiry_choices"] = [
            ("", "Any expiry"),
            ("expired", "Expired"),
            ("soon", "Expiring in 30 days"),
            ("has", "Has expiry date"),
            ("none", "No expiry date"),
        ]
        context["sort"] = sort
        context["total_count"] = context["paginator"].count if context.get("paginator") is not None else len(context["objects"])
        context["module_label"] = self.module.label if self.module else "Stock"
        return context


class StockMovementListView(ModuleListView):
    """Immutable stock movement history with filters."""

    template_name = "inventory/movements.html"

    def get_queryset(self):
        company = getattr(self.request, "company", None)
        if company is None:
            return StockMove.all_objects.none()
        qs = StockMove.all_objects.filter(company=company).select_related("product", "warehouse", "destination_warehouse", "created_by")
        get = self.request.GET
        query = (get.get("q") or "").strip()
        if query:
            qs = qs.filter(
                Q(product__name__icontains=query)
                | Q(product__sku__icontains=query)
                | Q(product__barcode__icontains=query)
                | Q(reference__icontains=query)
                | Q(reason__icontains=query)
                | Q(notes__icontains=query)
                | Q(batch_number__icontains=query)
            )
        product = (get.get("product") or "").strip()
        if product:
            qs = qs.filter(Q(product__sku__iexact=product) | Q(product__name__iexact=product))
        warehouse = (get.get("warehouse") or "").strip()
        if warehouse.isdigit():
            qs = qs.filter(Q(warehouse_id=int(warehouse)) | Q(destination_warehouse_id=int(warehouse)))
        move_type = (get.get("move_type") or "").strip()
        if move_type:
            qs = qs.filter(move_type=move_type)
        date_from = (get.get("date_from") or "").strip()
        date_to = (get.get("date_to") or "").strip()
        if date_from:
            try:
                qs = qs.filter(moved_at__date__gte=date.fromisoformat(date_from))
            except ValueError:
                pass
        if date_to:
            try:
                qs = qs.filter(moved_at__date__lte=date.fromisoformat(date_to))
            except ValueError:
                pass
        field, descending = _sort_columns(get.get("sort"), MOVE_SORT_FIELDS)
        if field:
            order = f"-{field}" if descending else field
            return qs.order_by(order, "-id")
        return qs.order_by("-moved_at", "-id")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        request = self.request
        company = getattr(request, "company", None)
        get = request.GET
        sort = (get.get("sort") or "").strip()
        context["columns"] = _sort_links(
            request,
            [
                ("when", "When"),
                ("product", "Product"),
                ("sku", "SKU"),
                ("warehouse", "Warehouse"),
                ("type", "Type"),
                ("quantity", "Change"),
                ("before", "Before"),
                ("after", "After"),
                ("reason", "Reason"),
                ("reference", "Reference"),
                ("user", "User"),
            ],
            MOVE_SORT_FIELDS,
            sort,
        )
        context["filters"] = {
            "q": (get.get("q") or "").strip(),
            "product": (get.get("product") or "").strip(),
            "warehouse": (get.get("warehouse") or "").strip(),
            "move_type": (get.get("move_type") or "").strip(),
            "date_from": (get.get("date_from") or "").strip(),
            "date_to": (get.get("date_to") or "").strip(),
            "sort": sort,
        }
        context["has_filters"] = any(
            context["filters"][key] for key in ("q", "product", "warehouse", "move_type", "date_from", "date_to")
        )
        context["warehouses"] = Warehouse.all_objects.filter(company=company).order_by("name") if company else Warehouse.all_objects.none()
        context["move_types"] = StockMove.MOVE_TYPES
        context["total_count"] = context["paginator"].count if context.get("paginator") is not None else len(context["objects"])
        return context


def _entry_form_view(request, form_class, *, title, subtitle, icon, submit_label, handler):
    """Render and process one individual stock entry form."""
    initial = {}
    get = request.GET
    product_param = (get.get("product") or "").strip()
    if product_param:
        initial["product"] = product_param
    for field_name in ("warehouse", "from_warehouse", "to_warehouse"):
        value = (get.get(field_name) or "").strip()
        if value.isdigit() and field_name in form_class.base_fields:
            initial[field_name] = int(value)
    batch = (get.get("batch") or "").strip()
    if batch and "batch_number" in form_class.base_fields:
        initial["batch_number"] = batch
    if request.method == "POST":
        form = form_class(request.POST, request=request)
    else:
        form = form_class(initial=initial, request=request)
    style_form(form)
    company = getattr(request, "company", None)
    context = {
        "title": title,
        "subtitle": subtitle,
        "icon": icon,
        "submit_label": submit_label,
        "form": form,
        "module": {"label": title, "icon": icon, "app_label": "inventory", "slug": "stock"},
        "products": product_options(company),
        "adjust_reasons": ADJUST_REASONS,
        "cancel_url": reverse("inventory_stock_list"),
        "movements_url": reverse("inventory_stock_movements"),
    }
    if request.method == "POST" and form.is_valid():
        try:
            handler(form, request)
        except ERPError as exc:
            form.add_error(None, str(exc))
        else:
            return redirect("inventory_stock_list")
    return render(request, "inventory/stock_form.html", context)


def _handle_add(form, request):
    d = form.cleaned_data
    product = d["product"]
    warehouse = d["warehouse"]
    move = services.add_stock_entry(
        product,
        warehouse,
        d["quantity"],
        unit_cost=d.get("unit_cost"),
        batch_number=d.get("batch_number", ""),
        expiry_date=d.get("expiry_date"),
        reference=d.get("reference", ""),
        notes=d.get("notes", ""),
        user=request.user,
    )
    messages.success(
        request,
        f"Added {move.quantity:.2f} units of {product.name} ({product.sku}) to {warehouse.name} ({warehouse.code}). "
        f"Quantity on hand is now {move.quantity_after:.2f}.",
    )


def _handle_set_level(form, request):
    d = form.cleaned_data
    product = d["product"]
    warehouse = d["warehouse"]
    move = services.set_stock_level_entry(
        product,
        warehouse,
        d["quantity"],
        unit_cost=d.get("unit_cost"),
        batch_number=d.get("batch_number", ""),
        expiry_date=d.get("expiry_date"),
        reference=d.get("reference", ""),
        notes=d.get("notes", ""),
        user=request.user,
    )
    if move is None:
        messages.info(
            request,
            f"No change. {product.name} ({product.sku}) in {warehouse.name} already has a stock level of {d['quantity']:.2f}.",
        )
        return
    change = move.quantity_after - move.quantity_before
    direction = "increase" if change > 0 else "decrease"
    messages.success(
        request,
        f"Stock level for {product.name} ({product.sku}) in {warehouse.name} set to {move.quantity_after:.2f}. "
        f"Recorded a stock adjustment ({direction}) of {abs(change):.2f}.",
    )


def _handle_adjust(form, request):
    d = form.cleaned_data
    product = d["product"]
    warehouse = d["warehouse"]
    move = services.adjust_stock_entry(
        product,
        warehouse,
        d["adjustment_type"],
        d["quantity"],
        batch_number=d.get("batch_number", ""),
        reference=d.get("reference", ""),
        reason=d.get("reason", ""),
        notes=d.get("notes", ""),
        user=request.user,
    )
    verb = "Increased" if d["adjustment_type"] == "increase" else "Decreased"
    messages.success(
        request,
        f"{verb} stock for {product.name} ({product.sku}) in {warehouse.name} by {move.quantity:.2f}. "
        f"Quantity on hand is now {move.quantity_after:.2f}.",
    )


def _handle_transfer(form, request):
    d = form.cleaned_data
    product = d["product"]
    source = d["from_warehouse"]
    destination = d["to_warehouse"]
    transfer = services.transfer_stock_entry(
        product,
        source,
        destination,
        d["quantity"],
        batch_number=d.get("batch_number", ""),
        reference=d.get("reference", ""),
        notes=d.get("notes", ""),
        user=request.user,
    )
    messages.success(
        request,
        f"Transferred {transfer.quantity:.2f} units of {product.name} ({product.sku}) from {source.name} to {destination.name}. "
        f"Transfer {transfer.number} completed.",
    )


@require_perm("inventory.update")
def stock_add(request):
    """Add stock for one product in one warehouse."""
    return _entry_form_view(
        request,
        AddStockForm,
        title="Add stock",
        subtitle="Receive stock for one product into a warehouse. A receipt movement is recorded.",
        icon="bi-box-arrow-in-down",
        submit_label="Add stock",
        handler=_handle_add,
    )


@require_perm("inventory.update")
def stock_set_level(request):
    """Set the exact stock level for one product, warehouse and batch."""
    return _entry_form_view(
        request,
        SetStockLevelForm,
        title="Set stock level",
        subtitle="Enter the final quantity on hand. The signed difference is recorded as a stock adjustment.",
        icon="bi-sliders",
        submit_label="Set stock level",
        handler=_handle_set_level,
    )


@require_perm("inventory.update")
def stock_adjust(request):
    """Increase or decrease stock with a reason."""
    return _entry_form_view(
        request,
        AdjustStockForm,
        title="Adjust stock",
        subtitle="Increase or decrease stock and record the reason for the audit trail.",
        icon="bi-pencil-square",
        submit_label="Record adjustment",
        handler=_handle_adjust,
    )


@require_perm("inventory.update")
def stock_transfer(request):
    """Transfer stock between two warehouses in one step."""
    return _entry_form_view(
        request,
        TransferStockForm,
        title="Transfer stock",
        subtitle="Move stock from a source warehouse to a destination warehouse. Batch and expiry are kept.",
        icon="bi-arrow-left-right",
        submit_label="Transfer stock",
        handler=_handle_transfer,
    )

IMPORT_KINDS = {
    "products": {
        "title": "Import products",
        "list_url": "inventory_products_list",
        "list_label": "Products",
        "columns": imports.PRODUCT_HEADERS,
        "required": imports.PRODUCT_REQUIRED,
        "validate": imports.validate_products,
        "apply": imports.apply_products,
        "example": (
            "sku,name,category,unit,type,cost_price,sale_price,tax_rate,reorder_level,barcode,description,active,quantity,warehouse\n"
            "WIDGET-01,Widget,Gadgets,pcs,goods,4.50,9.99,10,20,,A small widget,yes,25,WH-001"
        ),
        "help": [
            "Required columns: SKU and Name. Other columns are optional. Unknown columns are ignored.",
            "If the SKU already exists in this company, the product is updated. Empty cells keep the current value.",
            "For a new product, empty cells use defaults: unit pcs, type goods, prices 0, active yes.",
            "Quantity and warehouse are optional. Quantity is opening stock for a new product and writes a stock movement.",
            "When warehouse is empty, the default active warehouse is used. Use Import stock levels to change stock for existing products.",
            "Type must be goods or service. Active must be yes or no. A category is created when it does not exist.",
        ],
        "summary": lambda s: f"Imported {s['rows']} product row(s): {s['created']} new, {s['updated']} updated.",
    },
    "stock": {
        "title": "Import stock levels",
        "list_url": "inventory_stock_list",
        "list_label": "Stock Levels",
        "columns": imports.STOCK_HEADERS,
        "required": imports.STOCK_REQUIRED,
        "validate": imports.validate_stock,
        "apply": imports.apply_stock,
        "example": (
            "sku,warehouse,quantity,unit_cost,batch,expiry,reference,notes\n"
            "WIDGET-01,WH-001,25,4.50,B001,2026-12-31,COUNT-01,Month end count\n"
            "WIDGET-01,WH-002,10,4.50,B001,2026-12-31,COUNT-01,Month end count"
        ),
        "help": [
            "Required columns: SKU, Warehouse code and Quantity. Warehouse can be the code or the name.",
            "The SKU and warehouse must already exist in this company. Import products first to add new SKUs.",
            "Quantity is the final stock level for that product, warehouse and batch, not an amount to add. The app records the difference as a stock adjustment movement.",
            "Optional columns: unit_cost, batch, expiry, reference, notes. Batch is required when the product tracks batches. Expiry must be YYYY-MM-DD.",
            "The preview shows the existing quantity, imported quantity and difference. Nothing is saved until you confirm.",
            "All rows are checked first. If any row has an error, fix the file and check it again. Saving is atomic: all rows save or none save.",
        ],
        "summary": lambda s: f"Imported {s['rows']} stock level row(s): {s['added']} increased, {s['reduced']} reduced, {s['unchanged']} unchanged.",
    },
}


def _import_view(request, kind):
    spec = IMPORT_KINDS[kind]
    company = getattr(request, "company", None)
    context = {
        "kind": kind,
        "title": spec["title"],
        "list_url": spec["list_url"],
        "list_label": spec["list_label"],
        "columns": [(key, label, key in spec["required"]) for key, label in spec["columns"]],
        "example": spec["example"],
        "help": spec["help"],
        "result": None,
        "csv_text": "",
    }
    if request.method != "POST":
        return render(request, "inventory/import.html", context)
    if company is None:
        messages.error(request, "No active company. Select a company before importing.")
        return render(request, "inventory/import.html", context)
    stage = request.POST.get("stage", "")
    if stage == "preview":
        upload = request.FILES.get("file")
        if upload is None:
            messages.error(request, "Choose a CSV file to check.")
            return render(request, "inventory/import.html", context)
        try:
            text = imports.decode_upload(upload)
            result = spec["validate"](company, text)
        except imports.ImportFileError as exc:
            messages.error(request, str(exc))
            return render(request, "inventory/import.html", context)
        context["csv_text"] = text
        context["result"] = result
        return render(request, "inventory/import.html", context)
    if stage == "import":
        text = request.POST.get("csv_text", "")
        try:
            summary = spec["apply"](company, request.user, text)
        except imports.ImportFileError as exc:
            messages.error(request, str(exc))
            return render(request, "inventory/import.html", context)
        except imports.ImportErrors as exc:
            messages.error(request, str(exc))
            context["result"] = exc.result
            context["csv_text"] = text
            return render(request, "inventory/import.html", context)
        except ERPError as exc:
            messages.error(request, str(exc))
            context["csv_text"] = text
            return render(request, "inventory/import.html", context)
        messages.success(request, spec["summary"](summary))
        return redirect(spec["list_url"])
    messages.error(request, "Unknown import step. Upload the file again.")
    return render(request, "inventory/import.html", context)


@require_perm("inventory.create")
def product_import(request):
    """Preview and save products from a CSV file."""
    return _import_view(request, "products")


@require_perm("inventory.update")
def stock_import(request):
    """Preview and save stock levels from a CSV file."""
    return _import_view(request, "stock")


class ProductDetailView(ModuleDetailView):
    """Product detail with stock on hand taken from inventory."""

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["detail_fields"].append({"name": "in_stock", "label": "Stock on hand"})
        return context


@require_perm("inventory.view")
def product_label(request, pk):
    """Download a printable product label PDF."""
    product = get_object_or_404(Product, pk=pk)
    copies = request.GET.get("copies", 1)
    pdf = services.product_label_pdf(product, copies)
    response = HttpResponse(pdf, content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="label-{product.sku}.pdf"'
    return response


class TransferDetailView(ModuleDetailView):
    """Stock transfer detail with Dispatch and Receive buttons."""

    template_name = "inventory/transfer_detail.html"


@require_perm("inventory.update")
@require_POST
def transfer_complete(request, pk):
    """Complete a draft stock transfer from the web UI."""
    transfer = get_object_or_404(StockTransfer, pk=pk)
    try:
        services.complete_stock_transfer(transfer, request.user)
        messages.success(request, f"Transfer {transfer.number} completed.")
    except ERPError as exc:
        messages.error(request, str(exc))
    return redirect("inventory_transfers_detail", pk=transfer.pk)


@require_perm("inventory.update")
@require_POST
def transfer_dispatch(request, pk):
    """Dispatch a draft stock transfer. Stock is in transit until received."""
    transfer = get_object_or_404(StockTransfer, pk=pk)
    try:
        services.dispatch_stock_transfer(transfer, request.user)
        messages.success(request, f"Transfer {transfer.number} dispatched. Stock is in transit.")
    except ERPError as exc:
        messages.error(request, str(exc))
    return redirect("inventory_transfers_detail", pk=transfer.pk)


@require_perm("inventory.update")
@require_POST
def transfer_receive(request, pk):
    """Receive an in-transit stock transfer into the destination warehouse."""
    transfer = get_object_or_404(StockTransfer, pk=pk)
    try:
        services.receive_stock_transfer(transfer, request.user)
        messages.success(request, f"Transfer {transfer.number} received.")
    except ERPError as exc:
        messages.error(request, str(exc))
    return redirect("inventory_transfers_detail", pk=transfer.pk)
