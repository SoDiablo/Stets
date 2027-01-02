"""KVKK: the member's own data as JSON or PDF (#178). Owner: Kusai."""

import enum
import json
from base64 import b64encode
from collections.abc import Mapping
from datetime import date, datetime
from decimal import Decimal
from io import BytesIO
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.core.money import format_money
from app.core.pdf_fonts import BOLD, REGULAR, register_fonts
from app.core.time import format_date, format_datetime, to_iso_utc, utc_now

NAVY, BORDER, STRIPE = (colors.HexColor(code) for code in ("#13254A", "#DDE2EA", "#F5F7FA"))

# Section of `service.export_data` -> title and columns (key, header).
SECTIONS: dict[str, tuple[str, dict[str, str]]] = {
    "reservations": (
        "Randevular",
        {
            "facility": "Alan",
            "starts_at": "Başlangıç",
            "ends_at": "Bitiş",
            "status": "Durum",
            "status_reason": "Açıklama",
            "equipment": "Ekipman",
        },
    ),
    "entries": (
        "Tesise giriş ve çıkışlar",
        {
            "created_at": "Tarih",
            "facility": "Alan",
            "direction": "Yön",
            "method": "Yöntem",
            "result": "Sonuç",
            "refusal_reason": "Ret nedeni",
        },
    ),
    "subscriptions": (
        "Abonelikler",
        {
            "subscription_id": "No",
            "type": "Tür",
            "plan": "Plan",
            "starts_on": "Başlangıç",
            "ends_on": "Bitiş",
            "status": "Durum",
            "package_hours": "Paket saati",
            "price": "Fiyat",
        },
    ),
    "payments": (
        "Ödemeler",
        {
            "subscription_id": "Abonelik No",
            "paid_at": "Tarih",
            "amount": "Tutar",
            "method": "Yöntem",
        },
    ),
    "assignments": (
        "Zimmetler",
        {
            "equipment": "Ekipman",
            "quantity": "Miktar",
            "returned_qty": "İade edilen",
            "issue_date": "Veriliş",
            "due_date": "Son iade günü",
            "return_date": "İade tarihi",
            "status": "Durum",
        },
    ),
    "notifications": (
        "Uygulama içi bildirimler",
        {"created_at": "Tarih", "title": "Başlık", "message": "Mesaj"},
    ),
    "erasure_requests": (
        "KVKK talepleri",
        {
            "created_at": "Tarih",
            "status": "Durum",
            "reason": "Gerekçe",
            "decision_reason": "Karar açıklaması",
        },
    ),
}
PROFILE = {
    "full_name": "Ad soyad",
    "email": "E-posta",
    "phone": "Telefon",
    "created_at": "Kayıt tarihi",
    "privacy_notice_version": "Okunan Aydınlatma Metni sürümü",
    "privacy_notice_at": "Okunma tarihi",
    "photo_consent_at": "Fotoğraf onayı",
}
LABELS = {
    "AKTIF": "Aktif",
    "IPTAL": "İptal",
    "ERTELENDI": "Ertelendi",
    "TAMAMLANDI": "Tamamlandı",
    "GELMEDI": "Gelmedi",
    "KAPANDI": "Kapandı",
    "ACIK": "Açık",
    "GECIKMIS": "Gecikmiş",
    "BEKLIYOR": "Bekliyor",
    "ONAYLANDI": "Onaylandı",
    "REDDEDILDI": "Reddedildi",
    "SINIRSIZ": "Sınırsız Aylık",
    "PAKET": "Paket",
    "SABIT_SAAT": "Sabit Saat",
    "GIRIS": "Giriş",
    "CIKIS": "Çıkış",
    "KABUL": "Kabul",
    "RED": "Ret",
    "QR_OKUT": "Kapı kodu",
    "QR_OLUSTUR": "Üye QR'ı",
    "ERISIM_QR": "Erişim QR'ı",
    "NAKIT": "Nakit",
    "KART": "Kart",
    "HAVALE": "Havale",
}


def _plain(value: Any) -> Any:
    if isinstance(value, datetime):
        return to_iso_utc(value)
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, bytes):  # the photo, always a JPEG
        return f"data:image/jpeg;base64,{b64encode(value).decode()}"
    return str(value)


def to_json(data: Mapping[str, Any]) -> bytes:
    document = {"created_at": utc_now(), **data}
    return json.dumps(document, ensure_ascii=False, indent=2, default=_plain).encode()


def _text(value: Any) -> str:
    if value is None or value == "" or value == []:
        return "—"
    if isinstance(value, datetime):
        return format_datetime(value)
    if isinstance(value, date):
        return format_date(value)
    if isinstance(value, Decimal):
        return format_money(value)
    if isinstance(value, enum.Enum):
        return LABELS.get(value.value, value.value)
    if isinstance(value, list):
        return ", ".join(f"{item['quantity']} {item['name']}" for item in value)
    return str(value)


def _photo(image: bytes | None) -> list[Any]:
    if image is None:
        return []
    side = 30 * mm
    return [
        Image(BytesIO(image), side, side, kind="proportional", hAlign="LEFT"),
        Spacer(1, 2 * mm),
    ]


def to_pdf(data: Mapping[str, Any]) -> bytes:
    register_fonts()
    title = ParagraphStyle("title", fontName=BOLD, fontSize=15, leading=20, textColor=NAVY)
    heading = ParagraphStyle(
        "heading", fontName=BOLD, fontSize=11, leading=15, textColor=NAVY, spaceBefore=12
    )
    cell = ParagraphStyle("cell", fontName=REGULAR, fontSize=8, leading=11)
    head = ParagraphStyle("head", parent=cell, fontName=BOLD, textColor=colors.white)
    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
        title="Verilerim",
        author="STETS",
    )
    story: list[Any] = [
        Paragraph("STETS · Verilerim", title),
        Paragraph(f"Oluşturulma: {format_datetime(utc_now())}", cell),
        Spacer(1, 4 * mm),
        *_photo(data["profile"]["photo"]),
        *(
            Paragraph(f"<b>{label}:</b> {escape(_text(data['profile'][key]))}", cell)
            for key, label in PROFILE.items()
        ),
        Paragraph(f"<b>Telafi hakkı:</b> {data['makeup_hours']} saat", cell),
    ]
    for key, (name, columns) in SECTIONS.items():
        story += [Paragraph(name, heading), Spacer(1, 2 * mm)]
        rows = data[key]
        if not rows:
            story.append(Paragraph("Kayıt yok.", cell))
            continue
        table = Table(
            [[Paragraph(header, head) for header in columns.values()]]
            + [[Paragraph(escape(_text(row[column])), cell) for column in columns] for row in rows],
            colWidths=[document.width / len(columns)] * len(columns),
            repeatRows=1,
        )
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), NAVY),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, STRIPE]),
                    ("LINEBELOW", (0, 0), (-1, -1), 0.5, BORDER),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ]
            )
        )
        story.append(table)
    document.build(story)
    return buffer.getvalue()
