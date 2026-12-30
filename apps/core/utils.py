"""Shared utility helpers: encryption, QR codes, document exports and numbering."""

import base64
import csv
import hashlib
import io
from typing import Iterable, Sequence

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.db import transaction
from django.http import HttpResponse
from django.utils import timezone


def _fernet() -> Fernet:
    """Build a Fernet instance from FIELD_ENCRYPTION_KEY or a key derived from SECRET_KEY."""
    raw = settings.FIELD_ENCRYPTION_KEY or settings.SECRET_KEY
    try:
        return Fernet(raw.encode() if len(raw) == 44 else base64.urlsafe_b64encode(hashlib.sha256(raw.encode()).digest()))
    except (ValueError, TypeError):
        return Fernet(base64.urlsafe_b64encode(hashlib.sha256(str(raw).encode()).digest()))


def encrypt_value(value: str) -> str:
    """Encrypt a string with the project field encryption key."""
    if value is None or value == "":
        return value or ""
    return _fernet().encrypt(str(value).encode()).decode()


def decrypt_value(value: str) -> str:
    """Decrypt a string. Returns the input unchanged when it is not a valid ciphertext."""
    if not value:
        return value or ""
    try:
        return _fernet().decrypt(value.encode()).decode()
    except (InvalidToken, ValueError, TypeError, AttributeError):
        return value


def qr_code_data_uri(data: str) -> str:
    """Return a PNG QR code as a data URI for inline embedding."""
    import qrcode
    from qrcode.constants import ERROR_CORRECT_M

    qr = qrcode.QRCode(version=None, error_correction=ERROR_CORRECT_M, box_size=6, border=2)
    qr.add_data(data)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()


@transaction.atomic
def next_number(model, field: str, prefix: str = "", company=None, padding: int = 5) -> str:
    """Generate the next sequential business number such as INV-00042.

    Locks the rows of the tenant using SELECT ... FOR UPDATE on supported databases.
    """
    manager = getattr(model, "all_objects", model.objects)
    qs = manager.filter(**({} if company is None else {"company": company}))
    if hasattr(model, "company") and company is None:
        qs = manager.all()
    qs = qs.select_for_update()
    prefix_with_sep = f"{prefix}" if prefix else ""
    last = None
    for value in qs.filter(**{f"{field}__startswith": prefix_with_sep}).values_list(field, flat=True):
        match = str(value).replace(prefix_with_sep, "", 1)
        if match.isdigit():
            number = int(match)
            if last is None or number > last:
                last = number
    next_val = (last or 0) + 1
    return f"{prefix_with_sep}{next_val:0{padding}d}"


def export_csv(filename: str, headers: Sequence[str], rows: Iterable[Sequence]) -> HttpResponse:
    """Build a CSV HTTP response with the given header row and data rows."""
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    writer = csv.writer(response)
    writer.writerow(headers)
    for row in rows:
        writer.writerow(row)
    return response


def export_excel(filename: str, headers: Sequence[str], rows: Iterable[Sequence], sheet_title: str = "Sheet1") -> HttpResponse:
    """Build an Excel (.xlsx) HTTP response using openpyxl."""
    from openpyxl import Workbook
    from openpyxl.styles import Font

    wb = Workbook()
    ws = wb.active
    ws.title = sheet_title[:31]
    ws.append(list(headers))
    for cell in ws[1]:
        cell.font = Font(bold=True)
    for row in rows:
        ws.append(["" if value is None else value for value in row])
    for column_cells in ws.columns:
        width = max((len(str(c.value)) for c in column_cells if c.value is not None), default=8)
        ws.column_dimensions[column_cells[0].column_letter].width = min(max(width + 2, 10), 50)
    response = HttpResponse(content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    wb.save(response)
    return response


def export_pdf(filename: str, title: str, headers: Sequence[str], rows: Iterable[Sequence], subtitle: str = "") -> HttpResponse:
    """Build a simple tabular PDF HTTP response with reportlab."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=landscape(A4), leftMargin=12 * mm, rightMargin=12 * mm, topMargin=12 * mm, bottomMargin=12 * mm)
    styles = getSampleStyleSheet()
    story = [Paragraph(title, styles["Title"])]
    if subtitle:
        story.append(Paragraph(subtitle, styles["Normal"]))
    story.append(Spacer(1, 6 * mm))
    data = [list(headers)] + [["" if v is None else str(v) for v in row] for row in rows]
    table = Table(data, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f3a5f")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#b8c4d0")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f3f6f9")]),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    story.append(table)
    story.append(Spacer(1, 4 * mm))
    story.append(Paragraph(f"Generated {timezone.now():%Y-%m-%d %H:%M} UTC", styles["Italic"]))
    doc.build(story)
    response = HttpResponse(buffer.getvalue(), content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


def money(value) -> str:
    """Format a decimal as a two-decimal string."""
    return f"{float(value or 0):,.2f}"
