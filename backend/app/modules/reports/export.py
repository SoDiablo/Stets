"""Reports - a Report as a PDF (reportlab) or Excel (.xlsx, openpyxl) file. FR-41, UI-4 (#96).

Owner: Kusai (SoDiablo). Only this module's service and router use it.

The PDF embeds Plus Jakarta Sans (the UI font, SIL Open Font License, see fonts/OFL.txt):
reportlab's built-in fonts have no ğ, ş, ı or İ.
"""

from datetime import date, datetime
from io import BytesIO
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.core.time import format_date, format_datetime, to_local
from app.modules.reports.service import EXPORT_LIMIT, Column, ExportFormat, Report

FONT_DIR = Path(__file__).resolve().parent / "fonts"
REGULAR = "PlusJakartaSans"
BOLD = "PlusJakartaSans-Bold"

MEDIA_TYPES = {
    ExportFormat.PDF: "application/pdf",
    ExportFormat.XLSX: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}

# Design tokens (frontend/src/shared/styles/tokens.css).
NAVY = "13254A"
INK = "1A2233"
MUTED = "5B6577"
BORDER = "DDE2EA"
STRIPE = "F5F7FA"

EMPTY = "—"
NO_ROWS = "Seçilen ölçütlere uyan kayıt yok."


def file_name(report: Report, file_format: ExportFormat) -> str:
    """`stok-durumu-2026-12-15.pdf` (ASCII, safe in a Content-Disposition header)."""
    return f"{report.key}-{report.created_at:%Y-%m-%d}.{file_format.value}"


def render(report: Report, file_format: ExportFormat) -> bytes:
    return to_pdf(report) if file_format == ExportFormat.PDF else to_xlsx(report)


def _meta_lines(report: Report) -> list[str]:
    filters = " · ".join(f"{name}: {value}" for name, value in report.filters)
    lines = [
        f"Oluşturulma: {format_datetime(report.created_at)} · Kayıt: {len(report.rows)}",
        f"Filtreler: {filters}" if filters else "Filtre yok: tüm kayıtlar.",
    ]
    if report.truncated:
        lines.append(
            f"Yalnızca ilk {EXPORT_LIMIT:,} kayıt alındı (toplam {report.total:,}); "
            "tarih aralığını daraltın.".replace(",", ".")
        )
    return lines


def cell_text(column: Column, value: Any) -> str:
    """A value as the screen shows it: `1.250`, `08.12.2026`, `08.12.2026 14:30`, `—`."""
    if value is None or value == "":
        return EMPTY
    if column.kind == "number" and isinstance(value, int | float):
        return f"{value:,}".replace(",", ".")
    if isinstance(value, datetime):
        return format_datetime(value)
    if isinstance(value, date):
        return format_date(value)
    return str(value)


# --- PDF ---------------------------------------------------------------------------------------


def _register_fonts() -> None:
    if REGULAR in pdfmetrics.getRegisteredFontNames():
        return
    pdfmetrics.registerFont(TTFont(REGULAR, str(FONT_DIR / "PlusJakartaSans-Regular.ttf")))
    pdfmetrics.registerFont(TTFont(BOLD, str(FONT_DIR / "PlusJakartaSans-Bold.ttf")))
    pdfmetrics.registerFontFamily(REGULAR, normal=REGULAR, bold=BOLD)


def to_pdf(report: Report) -> bytes:
    _register_fonts()
    hex_color = colors.HexColor
    title_style = ParagraphStyle(
        "title", fontName=BOLD, fontSize=15, leading=19, textColor=hex_color(f"#{NAVY}")
    )
    meta_style = ParagraphStyle(
        "meta", fontName=REGULAR, fontSize=8.5, leading=12, textColor=hex_color(f"#{MUTED}")
    )
    cell_style = ParagraphStyle(
        "cell", fontName=REGULAR, fontSize=8, leading=10, textColor=hex_color(f"#{INK}")
    )
    number_style = ParagraphStyle("number", parent=cell_style, alignment=TA_RIGHT)
    head_style = ParagraphStyle("head", parent=cell_style, fontName=BOLD, textColor=colors.white)
    head_number_style = ParagraphStyle("head_number", parent=head_style, alignment=TA_RIGHT)

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=14 * mm,
        bottomMargin=16 * mm,
        title=report.title,
        author="STETS",
        subject="Spor Tesisi ve Ekipman Takip Sistemi",
    )
    story: list[Any] = [Paragraph(escape(f"STETS · {report.title}"), title_style)]
    story += [Paragraph(escape(line), meta_style) for line in _meta_lines(report)]
    story.append(Spacer(1, 5 * mm))

    if report.rows:
        numeric = [column.kind == "number" for column in report.columns]
        data = [
            [
                Paragraph(escape(column.header), head_number_style if num else head_style)
                for column, num in zip(report.columns, numeric, strict=True)
            ]
        ]
        data += [
            [
                Paragraph(escape(cell_text(column, value)), number_style if num else cell_style)
                for column, value, num in zip(report.columns, row, numeric, strict=True)
            ]
            for row in report.rows
        ]
        unit = doc.width / sum(column.width for column in report.columns)
        table = Table(
            data, colWidths=[column.width * unit for column in report.columns], repeatRows=1
        )
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), hex_color(f"#{NAVY}")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, hex_color(f"#{STRIPE}")]),
                    ("LINEBELOW", (0, 0), (-1, -1), 0.5, hex_color(f"#{BORDER}")),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                    ("LEFTPADDING", (0, 0), (-1, -1), 5),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        story.append(table)
    else:
        story.append(Paragraph(NO_ROWS, cell_style))

    def footer(canvas: Any, document: Any) -> None:
        canvas.saveState()
        canvas.setFont(REGULAR, 7.5)
        canvas.setFillColor(hex_color(f"#{MUTED}"))
        y = 9 * mm
        canvas.drawString(document.leftMargin, y, f"STETS · {report.title}")
        canvas.drawRightString(
            document.pagesize[0] - document.rightMargin, y, f"Sayfa {document.page}"
        )
        canvas.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()


# --- Excel -------------------------------------------------------------------------------------


def _excel_value(column: Column, value: Any) -> tuple[Any, str | None]:
    """The cell value and its number format: real numbers and dates, so Excel can sort them."""
    if value is None or value == "":
        return None, None
    if isinstance(value, datetime):
        return to_local(value).replace(tzinfo=None), "DD.MM.YYYY HH:MM"
    if isinstance(value, date):
        return value, "DD.MM.YYYY"
    if column.kind == "number" and isinstance(value, int | float):
        return value, "#,##0"
    return str(value), None


def to_xlsx(report: Report) -> bytes:
    book = Workbook()
    sheet = book.active
    sheet.title = report.title[:31]
    book.properties.creator = "STETS"
    book.properties.title = report.title

    sheet.append([f"STETS · {report.title}"])
    sheet["A1"].font = Font(bold=True, size=14, color=NAVY)
    for line in _meta_lines(report):
        sheet.append([line])
        sheet.cell(sheet.max_row, 1).font = Font(color=MUTED)

    header_row = sheet.max_row + 2  # one empty row above the table
    for index, column in enumerate(report.columns, start=1):
        cell = sheet.cell(header_row, index, column.header)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor=NAVY)
        if column.kind == "number":
            cell.alignment = Alignment(horizontal="right")

    widths = [len(column.header) for column in report.columns]
    for offset, row in enumerate(report.rows, start=1):
        for index, (column, raw) in enumerate(zip(report.columns, row, strict=True), start=1):
            value, number_format = _excel_value(column, raw)
            cell = sheet.cell(header_row + offset, index)
            cell.value = value
            if isinstance(value, str):
                # Text stays text: a note such as "=1+1" must never become a formula.
                cell.data_type = "s"
            if number_format:
                cell.number_format = number_format
            widths[index - 1] = max(widths[index - 1], len(cell_text(column, raw)))
    if not report.rows:
        sheet.cell(header_row + 1, 1, NO_ROWS)

    for index, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = min(width + 2, 60)
    sheet.freeze_panes = sheet.cell(header_row + 1, 1)
    if report.rows:
        last = get_column_letter(len(report.columns))
        sheet.auto_filter.ref = f"A{header_row}:{last}{header_row + len(report.rows)}"

    buffer = BytesIO()
    book.save(buffer)
    return buffer.getvalue()
