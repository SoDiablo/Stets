"""QR codes as SVG (screen) and PDF (print). Owner: Kusai (P3-K4)."""

from dataclasses import dataclass
from io import BytesIO
from typing import Any
from xml.sax.saxutils import escape

from reportlab.graphics.barcode.qrencoder import QRCode, QRErrorCorrectLevel
from reportlab.graphics.shapes import Drawing, Rect
from reportlab.lib.colors import HexColor, black
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer

from app.core.pdf_fonts import BOLD, REGULAR, register_fonts

QUIET_ZONE = 4  # light modules a reader needs around the code


def _dark_modules(text: str) -> tuple[int, list[tuple[int, int]]]:
    """Side length with the quiet zone, and (column, row from the top) of every dark module."""
    qr = QRCode(None, QRErrorCorrectLevel.M)
    qr.addData(text)
    qr.make()
    count = qr.getModuleCount()
    dark = [
        (column + QUIET_ZONE, row + QUIET_ZONE)
        for row in range(count)
        for column in range(count)
        if qr.isDark(row, column)
    ]
    return count + 2 * QUIET_ZONE, dark


def to_svg(text: str) -> str:
    size, dark = _dark_modules(text)
    path = "".join(f"M{x} {y}h1v1h-1z" for x, y in dark)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" '
        f'shape-rendering="crispEdges"><path fill="#fff" d="M0 0h{size}v{size}H0z"/>'
        f'<path d="{path}"/></svg>'
    )


def _drawing(text: str, side: float) -> Drawing:
    size, dark = _dark_modules(text)
    module = side / size
    drawing = Drawing(side, side)
    drawing.hAlign = "CENTER"  # ignored as a constructor argument
    for x, y in dark:
        bottom = side - (y + 1) * module  # PDF coordinates start at the bottom
        drawing.add(Rect(x * module, bottom, module, module, fillColor=black, strokeColor=None))
    return drawing


@dataclass(frozen=True)
class PrintPage:
    heading: str
    title: str
    code: str
    lines: list[str]


def to_pdf(title: str, pages: list[PrintPage]) -> bytes:
    """One A4 page per code: heading, large title, QR, explanation."""
    register_fonts()
    base = ParagraphStyle(
        "base", fontName=REGULAR, alignment=TA_CENTER, textColor=HexColor(0x13254A)
    )
    heading = ParagraphStyle("heading", parent=base, fontSize=24, leading=30)
    big = ParagraphStyle("big", parent=base, fontName=BOLD, fontSize=54, leading=66)
    text = ParagraphStyle("text", parent=base, fontSize=13, leading=20)
    side = 130 * mm

    story: list[Any] = []
    for page in pages:
        if story:
            story.append(PageBreak())
        story += [
            Paragraph(escape(page.heading), heading),
            Paragraph(escape(page.title), big),
            Spacer(1, 4 * mm),
            _drawing(page.code, side),
            Spacer(1, 4 * mm),
            *(Paragraph(escape(line), text) for line in page.lines),
        ]
    buffer = BytesIO()
    SimpleDocTemplate(buffer, pagesize=A4, title=title, author="STETS").build(story)
    return buffer.getvalue()
