"""Bulk CSV import for products and stock levels.

Each import runs in two steps: validate every row and show a preview with the
problems, then apply the rows only when no row has an error.
"""

import csv
import io
from datetime import datetime
from decimal import Decimal, InvalidOperation

from django.db import transaction

from apps.warehouse.models import Warehouse

from . import services
from .models import Product, ProductCategory, StockItem

MAX_ROWS = 2000
MAX_BYTES = 2 * 1024 * 1024
ZERO = Decimal("0.00")

PRODUCT_HEADERS = [
    ("sku", "SKU"),
    ("name", "Name"),
    ("category", "Category"),
    ("unit", "Unit"),
    ("type", "Type"),
    ("cost_price", "Cost price"),
    ("sale_price", "Sale price"),
    ("tax_rate", "Tax rate"),
    ("reorder_level", "Reorder level"),
    ("barcode", "Barcode"),
    ("description", "Description"),
    ("active", "Active"),
    ("quantity", "Quantity"),
    ("warehouse", "Warehouse"),
]
PRODUCT_REQUIRED = ("sku", "name")
PRODUCT_ALIASES = {
    "product_type": "type",
    "reorder": "reorder_level",
    "reorder_point": "reorder_level",
    "is_active": "active",
    "cost": "cost_price",
    "price": "sale_price",
    "qty": "quantity",
    "stock": "quantity",
    "stock_level": "quantity",
    "opening_stock": "quantity",
    "opening_quantity": "quantity",
    "warehouse_code": "warehouse",
    "warehouse_name": "warehouse",
}

STOCK_HEADERS = [
    ("sku", "SKU"),
    ("warehouse", "Warehouse code"),
    ("quantity", "Quantity"),
    ("unit_cost", "Unit cost"),
    ("batch", "Batch"),
    ("expiry", "Expiry"),
    ("reference", "Reference"),
    ("notes", "Notes"),
]
STOCK_REQUIRED = ("sku", "warehouse", "quantity")
STOCK_ALIASES = {
    "warehouse_code": "warehouse",
    "warehouse_name": "warehouse",
    "batch_number": "batch",
    "expiry_date": "expiry",
    "qty": "quantity",
    "cost": "unit_cost",
    "ref": "reference",
    "note": "notes",
}

TRUE_VALUES = {"1", "yes", "y", "true"}
FALSE_VALUES = {"0", "no", "n", "false"}


class ImportFileError(Exception):
    """The file itself cannot be read or lacks required columns."""


class ImportErrors(Exception):
    """Raised when apply is called on rows that have errors."""

    def __init__(self, message, result=None):
        super().__init__(message)
        self.result = result


def decode_upload(uploaded) -> str:
    """Read an uploaded CSV file and return its text (UTF-8, BOM allowed)."""
    data = uploaded.read()
    if not data:
        raise ImportFileError("The file is empty.")
    if len(data) > MAX_BYTES:
        raise ImportFileError("The file is larger than 2 MB. Split it into smaller files.")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ImportFileError("The file must be UTF-8 CSV text.")


def _normalize_header(value: str) -> str:
    return (value or "").strip().lower().replace("-", "_").replace(" ", "_")


def _parse_csv(text: str, headers, required, aliases) -> list[tuple[int, dict, bool]]:
    """Return (line number, values by column key, extra cells flag) for each data row."""
    keys = [key for key, _label in headers]
    labels = dict(headers)
    text = (text or "").lstrip("\ufeff")
    if len(text) > MAX_BYTES:
        raise ImportFileError("The file is larger than 2 MB. Split it into smaller files.")
    non_empty = [line for line in text.splitlines() if line.strip()]
    if not non_empty:
        raise ImportFileError("The file has no rows.")
    counts = {delimiter: non_empty[0].count(delimiter) for delimiter in (",", ";", "\t")}
    delimiter = max(counts, key=counts.get)
    if not counts[delimiter]:
        delimiter = ","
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
                key = _normalize_header(cell)
                key = aliases.get(key, key)
                if key not in keys:
                    header.append(None)
                    continue
                if key in header:
                    raise ImportFileError(f"Column {labels[key]} appears more than once in the header row.")
                header.append(key)
            missing = [labels[key] for key in required if key not in header]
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


def _parse_decimal(raw: str, label: str, *, max_digits: int, places: int, maximum=None):
    """Parse a decimal cell. Returns (Decimal or None, error message or None)."""
    try:
        value = Decimal(raw)
    except (InvalidOperation, ValueError):
        return None, f"{label} must be a number."
    if not value.is_finite():
        return None, f"{label} must be a number."
    if value < ZERO:
        return None, f"{label} cannot be negative."
    if maximum is not None and value > maximum:
        return None, f"{label} must be {maximum} or less."
    if value.as_tuple().exponent < -places:
        return None, f"{label} can have at most {places} decimal places."
    try:
        quantized = value.quantize(Decimal(1).scaleb(-places))
    except InvalidOperation:
        return None, f"{label} is too large."
    if len(quantized.as_tuple().digits) > max_digits:
        return None, f"{label} is too large."
    return quantized, None


def _parse_bool(raw: str):
    value = (raw or "").strip().lower()
    if value in TRUE_VALUES:
        return True, None
    if value in FALSE_VALUES:
        return False, None
    return None, "Active must be yes or no."


def _actor(user):
    return user if (user is not None and getattr(user, "is_authenticated", False)) else None


def validate_products(company, text: str) -> dict:
    """Check every product row. Nothing is saved. Returns preview rows and errors."""
    rows = _parse_csv(text, PRODUCT_HEADERS, PRODUCT_REQUIRED, PRODUCT_ALIASES)
    existing = {product.sku.lower(): product for product in Product.all_objects.filter(company=company)}
    categories = {category.name.lower() for category in ProductCategory.all_objects.filter(company=company)}
    warehouses = list(Warehouse.all_objects.filter(company=company, is_active=True).order_by("-is_default", "name"))
    by_code = {warehouse.code.lower(): warehouse for warehouse in warehouses}
    by_name = {warehouse.name.lower(): warehouse for warehouse in warehouses}
    default_warehouse = warehouses[0] if warehouses else None
    seen = {}
    results = []
    for line_no, data, extra in rows:
        errors = []
        if extra:
            errors.append("This row has more values than the header row.")
        raw = {key: data.get(key, "") for key, _label in PRODUCT_HEADERS}
        sku = raw["sku"]
        product = existing.get(sku.lower()) if sku else None
        if not sku:
            errors.append("SKU is required.")
        elif len(sku) > 60:
            errors.append("SKU can have at most 60 characters.")
        sku_key = sku.lower() if sku else ""
        if sku_key and sku_key in seen:
            errors.append(f"SKU {sku} is already used on line {seen[sku_key]}.")
        if not raw["name"] and product is None:
            errors.append("Name is required for a new product.")
        elif len(raw["name"]) > 180:
            errors.append("Name can have at most 180 characters.")
        if len(raw["category"]) > 120:
            errors.append("Category can have at most 120 characters.")
        if len(raw["unit"]) > 20:
            errors.append("Unit can have at most 20 characters.")
        if len(raw["barcode"]) > 80:
            errors.append("Barcode can have at most 80 characters.")
        product_type = None
        if raw["type"]:
            if raw["type"].lower() in {"goods", "service"}:
                product_type = raw["type"].lower()
            else:
                errors.append("Type must be goods or service.")
        numbers = {}
        for key, label, max_digits, places, maximum in (
            ("cost_price", "Cost price", 14, 2, None),
            ("sale_price", "Sale price", 14, 2, None),
            ("tax_rate", "Tax rate", 5, 2, Decimal("100")),
            ("reorder_level", "Reorder level", 14, 2, None),
            ("quantity", "Quantity", 16, 2, None),
        ):
            if raw[key] == "":
                numbers[key] = None
                continue
            value, error = _parse_decimal(raw[key], label, max_digits=max_digits, places=places, maximum=maximum)
            if error:
                errors.append(error)
            numbers[key] = value
        active = None
        if raw["active"]:
            active, error = _parse_bool(raw["active"])
            if error:
                errors.append(error)
        opening_quantity = None
        opening_warehouse = None
        quantity = numbers["quantity"]
        if product is None and quantity is not None and quantity > 0:
            if (product_type or "goods") == "service":
                errors.append("Quantity applies to goods products only.")
            elif raw["warehouse"]:
                opening_warehouse = by_code.get(raw["warehouse"].lower()) or by_name.get(raw["warehouse"].lower())
                if opening_warehouse is None:
                    errors.append(f"No active warehouse has code or name {raw['warehouse']}.")
            else:
                opening_warehouse = default_warehouse
                if opening_warehouse is None:
                    errors.append("Create an active warehouse before adding stock quantity.")
            if opening_warehouse is not None:
                opening_quantity = quantity
        if not errors and sku_key:
            seen[sku_key] = line_no
        if errors:
            action, label = "error", "Error"
            detail = "Not saved."
        elif product is not None:
            action, label = "update", "Update"
            detail = "Updates the existing product."
            if quantity is not None and quantity > 0:
                detail += " Quantity is ignored for existing products. Use Import stock levels to change stock."
        else:
            action, label = "create", "New"
            detail = "New product."
            if raw["category"] and raw["category"].lower() not in categories:
                detail += f" New category: {raw['category']}."
            if opening_quantity is not None:
                detail += f" Opening stock {opening_quantity} at {opening_warehouse.code}."
        results.append(
            {
                "line": line_no,
                "action": action,
                "action_label": label,
                "errors": errors,
                "detail": detail,
                "values": [raw[key] for key, _label in PRODUCT_HEADERS],
                "data": {
                    "sku": sku,
                    "name": raw["name"],
                    "category": raw["category"],
                    "unit": raw["unit"],
                    "type": product_type,
                    "cost_price": numbers["cost_price"],
                    "sale_price": numbers["sale_price"],
                    "tax_rate": numbers["tax_rate"],
                    "reorder_level": numbers["reorder_level"],
                    "barcode": raw["barcode"],
                    "description": raw["description"],
                    "active": active,
                    "opening_quantity": opening_quantity,
                    "opening_warehouse": opening_warehouse,
                },
            }
        )
    error_count = sum(1 for row in results if row["errors"])
    return {"kind": "products", "rows": results, "error_count": error_count, "can_import": error_count == 0}


@transaction.atomic
def apply_products(company, user, text: str) -> dict:
    """Create or update products from a checked CSV. Refuses files with row errors."""
    result = validate_products(company, text)
    if not result["can_import"]:
        raise ImportErrors("The file has errors. Fix them before saving.", result=result)
    actor = _actor(user)
    categories = {category.name.lower(): category for category in ProductCategory.all_objects.filter(company=company)}
    existing = {product.sku.lower(): product for product in Product.all_objects.filter(company=company)}
    created = updated = 0
    for row in result["rows"]:
        d = row["data"]
        product = existing.get(d["sku"].lower())
        category = None
        if d["category"]:
            key = d["category"].lower()
            category = categories.get(key)
            if category is None:
                category = ProductCategory.all_objects.create(company=company, name=d["category"], created_by=actor)
                categories[key] = category
        if product is None:
            product = Product.all_objects.create(
                company=company,
                created_by=actor,
                sku=d["sku"],
                name=d["name"],
                category=category,
                description=d["description"],
                unit=d["unit"] or "pcs",
                product_type=d["type"] or "goods",
                barcode=d["barcode"],
                cost_price=d["cost_price"] if d["cost_price"] is not None else ZERO,
                sale_price=d["sale_price"] if d["sale_price"] is not None else ZERO,
                tax_rate=d["tax_rate"] if d["tax_rate"] is not None else ZERO,
                reorder_level=d["reorder_level"] if d["reorder_level"] is not None else ZERO,
                is_active=True if d["active"] is None else d["active"],
            )
            existing[d["sku"].lower()] = product
            if d["opening_quantity"]:
                services.receive_stock(
                    product,
                    d["opening_warehouse"],
                    d["opening_quantity"],
                    unit_cost=product.cost_price,
                    reference="CSV-IMPORT",
                    user=actor,
                    move_type="opening",
                    reason="Opening stock",
                )
            created += 1
            continue
        fields = []
        if d["name"]:
            product.name = d["name"]
            fields.append("name")
        if d["category"]:
            product.category = category
            fields.append("category")
        if d["description"]:
            product.description = d["description"]
            fields.append("description")
        if d["unit"]:
            product.unit = d["unit"]
            fields.append("unit")
        if d["type"]:
            product.product_type = d["type"]
            fields.append("product_type")
        if d["barcode"]:
            product.barcode = d["barcode"]
            fields.append("barcode")
        for key in ("cost_price", "sale_price", "tax_rate", "reorder_level"):
            if d[key] is not None:
                setattr(product, key, d[key])
                fields.append(key)
        if d["active"] is not None:
            product.is_active = d["active"]
            fields.append("is_active")
        if fields:
            fields.append("updated_at")
            product.save(update_fields=fields)
        updated += 1
    return {"created": created, "updated": updated, "rows": len(result["rows"])}


def validate_stock(company, text: str) -> dict:
    """Check every stock level row. Nothing is saved. Returns preview rows and errors."""
    rows = _parse_csv(text, STOCK_HEADERS, STOCK_REQUIRED, STOCK_ALIASES)
    products = {product.sku.lower(): product for product in Product.all_objects.filter(company=company)}
    warehouses = list(Warehouse.all_objects.filter(company=company))
    by_code = {warehouse.code.lower(): warehouse for warehouse in warehouses}
    by_name = {warehouse.name.lower(): warehouse for warehouse in warehouses}
    items = {
        (item.product_id, item.warehouse_id, item.batch_number): item
        for item in StockItem.all_objects.filter(company=company)
    }
    seen = {}
    results = []
    for line_no, data, extra in rows:
        errors = []
        if extra:
            errors.append("This row has more values than the header row.")
        raw = {key: data.get(key, "") for key, _label in STOCK_HEADERS}
        sku = raw["sku"]
        product = products.get(sku.lower()) if sku else None
        if not sku:
            errors.append("SKU is required.")
        elif product is None:
            errors.append(f"No product has SKU {sku}.")
        elif product.product_type == "service":
            errors.append(f"Product {product.sku} is a service product and does not hold stock.")
        warehouse = None
        if not raw["warehouse"]:
            errors.append("Warehouse code is required.")
        else:
            warehouse = by_code.get(raw["warehouse"].lower()) or by_name.get(raw["warehouse"].lower())
            if warehouse is None:
                errors.append(f"No warehouse has code or name {raw['warehouse']}.")
            elif not warehouse.is_active:
                errors.append(f"Warehouse {warehouse.code} is inactive.")
        quantity = None
        if raw["quantity"] == "":
            errors.append("Quantity is required.")
        else:
            quantity, error = _parse_decimal(raw["quantity"], "Quantity", max_digits=16, places=2)
            if error:
                errors.append(error)
        unit_cost = None
        if raw["unit_cost"]:
            unit_cost, error = _parse_decimal(raw["unit_cost"], "Unit cost", max_digits=14, places=2)
            if error:
                errors.append(error)
        batch = raw["batch"]
        if len(batch) > 60:
            errors.append("Batch can have at most 60 characters.")
        if product is not None and product.track_batches and not batch:
            errors.append("Batch is required because this product tracks batches.")
        expiry = None
        if raw["expiry"]:
            try:
                expiry = datetime.strptime(raw["expiry"], "%Y-%m-%d").date()
            except ValueError:
                errors.append("Expiry must be a date in the form YYYY-MM-DD.")
        if len(raw["reference"]) > 80:
            errors.append("Reference can have at most 80 characters.")
        if len(raw["notes"]) > 250:
            errors.append("Notes can have at most 250 characters.")
        key = None
        if product is not None and warehouse is not None:
            key = (product.pk, warehouse.pk, batch)
            if key in seen:
                batch_label = f", batch '{batch}'" if batch else ""
                errors.append(f"SKU {sku}, warehouse {warehouse.code}{batch_label} is already used on line {seen[key]}.")
        current = ZERO
        if key is not None and key in items:
            current = Decimal(items[key].quantity or 0)
        diff = (quantity - current) if quantity is not None else ZERO
        if not errors and key is not None:
            seen[key] = line_no
        if errors:
            action, label, detail = "error", "Error", "Not saved."
        elif diff > 0:
            action, label, detail = "add", f"Add {diff}", f"On hand: {current}."
        elif diff < 0:
            action, label, detail = "reduce", f"Reduce {-diff}", f"On hand: {current}."
        else:
            action, label, detail = "unchanged", "No change", f"On hand: {current}."
        results.append(
            {
                "line": line_no,
                "action": action,
                "action_label": label,
                "errors": errors,
                "detail": detail,
                "values": [raw[key] for key, _label in STOCK_HEADERS],
                "data": {
                    "product": product,
                    "warehouse": warehouse,
                    "quantity": quantity,
                    "unit_cost": unit_cost,
                    "batch": batch,
                    "expiry": expiry,
                    "reference": raw["reference"],
                    "notes": raw["notes"],
                    "current": current,
                    "existing": current,
                    "imported": quantity,
                    "diff": diff,
                    "difference": diff,
                },
            }
        )
    error_count = sum(1 for row in results if row["errors"])
    return {"kind": "stock", "rows": results, "error_count": error_count, "can_import": error_count == 0}


@transaction.atomic
def apply_stock(company, user, text: str) -> dict:
    """Set stock levels from a checked CSV. Refuses files with row errors."""
    result = validate_stock(company, text)
    if not result["can_import"]:
        raise ImportErrors("The file has errors. Fix them before saving.", result=result)
    added = reduced = unchanged = 0
    for row in result["rows"]:
        d = row["data"]
        services.set_stock_level(
            d["product"],
            d["warehouse"],
            d["quantity"],
            batch_number=d["batch"],
            expiry_date=d["expiry"],
            unit_cost=d["unit_cost"],
            user=user,
            reference=d["reference"] or "CSV-IMPORT",
            notes=d["notes"],
        )
        if d["diff"] > 0:
            added += 1
        elif d["diff"] < 0:
            reduced += 1
        else:
            unchanged += 1
    return {"added": added, "reduced": reduced, "unchanged": unchanged, "rows": len(result["rows"])}
