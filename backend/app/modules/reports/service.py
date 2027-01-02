"""Reports (preview and PDF/Excel export) - service layer.

Owner: Kusai (SoDiablo). UI-4 (#96), FR-39 - FR-41.

Read only. Every report is built from the providers' public list functions with the same
filters as the Raporlar screen, so a file holds exactly what the screen lists (every page, at
most EXPORT_LIMIT rows). Turning a report into PDF or Excel is in `export.py`.

Business rules live here. Other modules import only this file.
"""

from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from enum import StrEnum
from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import ValidationFailedError
from app.core.pagination import MAX_PAGE_SIZE, Page, PageParams
from app.core.time import format_date, local_now
from app.modules.assignments import service as assignments
from app.modules.facilities.facilities import service as facilities
from app.modules.facilities.maintenance import service as maintenance
from app.modules.inventory import service as inventory
from app.modules.reports.schemas import (
    CollectionReportItem,
    ReservationReportItem,
    SubscriptionReportItem,
)
from app.modules.reservations import service as reservations
from app.modules.subscriptions import service as subscriptions

# The providers' filter enums, for the router's query parameters.
StockState = inventory.StockState
MovementType = inventory.MovementType
AssignmentStatus = assignments.AssignmentStatus
ReservationStatus = reservations.ReservationStatus
SubscriptionType = subscriptions.SubscriptionType
SubscriptionState = subscriptions.SubscriptionState
PaymentStatus = subscriptions.PaymentStatus
PaymentFilter = subscriptions.PaymentFilter
PaymentMethod = subscriptions.PaymentMethod

# A file never grows beyond this; the header then says that only the first rows are shown.
EXPORT_LIMIT = 5000

DATE_RANGE = "Başlangıç tarihi bitiş tarihinden sonra olamaz."


class ExportFormat(StrEnum):
    PDF = "pdf"
    XLSX = "xlsx"


# Turkish labels, the same as frontend/src/shared/labels/tr.ts.
STOCK_STATE_LABELS = {"YETERLI": "Yeterli", "DUSUK": "Düşük Stok", "TUKENDI": "Tükendi"}
EQUIPMENT_STATUS_LABELS = {"AKTIF": "Aktif", "PASIF": "Pasif", "HURDA": "Hurda"}
MOVEMENT_TYPE_LABELS = {
    "GIRIS": "Giriş",
    "CIKIS": "Çıkış",
    "ZIMMET": "Zimmet",
    "IADE": "İade",
    "DUZELTME": "Düzeltme",
    "HURDA": "Hurda",
    "ARIZA": "Arızaya Ayrıldı",
    "ONARIM": "Onarımdan Döndü",
}
ASSIGNMENT_STATUS_LABELS = {"ACIK": "Aktif", "GECIKMIS": "Gecikmiş", "KAPANDI": "Kapandı"}
RESERVATION_STATUS_LABELS = {
    "AKTIF": "Aktif",
    "IPTAL": "İptal",
    "ERTELENDI": "Ertelendi",
    "TAMAMLANDI": "Tamamlandı",
    "GELMEDI": "Gelmedi",
}
SUBSCRIPTION_TYPE_LABELS = {
    "SINIRSIZ": "Sınırsız Aylık",
    "PAKET": "Paket",
    "SABIT_SAAT": "Sabit Saat",
}
SUBSCRIPTION_STATE_LABELS = {"AKTIF": "Aktif", "EK_SURE": "Ek sürede", "KAPANDI": "Kapandı"}
PAYMENT_STATUS_LABELS = {"ODEME_BEKLENIYOR": "Ödeme bekleniyor", "ODENDI": "Ödendi"}
PAYMENT_STATE_LABELS = PAYMENT_STATUS_LABELS | {
    "KISMI": "Kısmi ödendi",
    "GECIKTI": "Gecikti",
    "ODENMEDI": "Ödemesi tamamlanmayanlar",
}

# D-04, as on the Stock screen: the sign shows the effect on the usable stock.
PLUS_TYPES = frozenset({"GIRIS", "IADE", "ONARIM"})
MINUS_TYPES = frozenset({"CIKIS", "ZIMMET"})


@dataclass(frozen=True)
class Column:
    header: str
    # text | number | money | date (a date or a timestamp) | datetime
    kind: str = "text"
    # Relative width in the PDF.
    width: float = 1.0


@dataclass
class Report:
    # File name stem, "stok-durumu".
    key: str
    # "Stok Durumu Raporu"
    title: str
    columns: list[Column]
    rows: list[list[Any]]
    # ("Tarih", "01.12.2026 – 15.12.2026"), only the filters that are set.
    filters: list[tuple[str, str]] = field(default_factory=list)
    total: int = 0
    created_at: datetime = field(default_factory=local_now)

    @property
    def truncated(self) -> bool:
        return self.total > len(self.rows)


def _code(value: Any) -> str | None:
    if value is None:
        return None
    return str(getattr(value, "value", value))


def _label(labels: dict[str, str], value: Any) -> str | None:
    code = _code(value)
    return labels.get(code, code) if code is not None else None


def _all_items(fetch: Callable[[PageParams], Page[Any]]) -> tuple[list[Any], int]:
    """Every page of a provider list (up to EXPORT_LIMIT) and the provider's total."""
    items: list[Any] = []
    number = 1
    while True:
        page = fetch(PageParams(page=number, page_size=MAX_PAGE_SIZE))
        items.extend(page.items)
        if not page.items or len(items) >= min(page.total, EXPORT_LIMIT):
            return items[:EXPORT_LIMIT], page.total
        number += 1


def _check_range(
    date_from: date | None, date_to: date | None, field_name: str = "date_from"
) -> None:
    if date_from is not None and date_to is not None and date_from > date_to:
        raise ValidationFailedError({field_name: DATE_RANGE})


def _range_filter(
    date_from: date | None, date_to: date | None, label: str = "Tarih"
) -> list[tuple[str, str]]:
    if date_from and date_to:
        return [(label, f"{format_date(date_from)} – {format_date(date_to)}")]
    if date_from:
        return [(label, f"{format_date(date_from)} ve sonrası")]
    if date_to:
        return [(label, f"{format_date(date_to)} ve öncesi")]
    return []


def signed_quantity(movement: dict[str, Any]) -> str:
    """`+12 adet`, `-3 adet`, or `2 adet` for Arıza and Hurda (they change the faulty stock)."""
    kind = _code(movement["movement_type"])
    amount = f"{movement['quantity']:,}".replace(",", ".")
    if kind == "DUZELTME":
        sign = "-" if _code(movement["direction"]) == "EKSI" else "+"
    else:
        sign = "+" if kind in PLUS_TYPES else "-" if kind in MINUS_TYPES else ""
    return f"{sign}{amount} {movement['unit']}"


# --- Stok Durumu -------------------------------------------------------------------------------


def stock_status(
    session: Session,
    *,
    q: str | None = None,
    category_id: int | None = None,
    stock_state: StockState | None = None,
) -> Report:
    """FR-39: every product with its stock, minimum stock, faulty stock and status."""
    items, total = _all_items(
        lambda params: inventory.list_equipment(
            session, params, q=q, category_id=category_id, stock_state=stock_state
        )
    )
    filters: list[tuple[str, str]] = []
    if q:
        filters.append(("Arama", q))
    if category_id is not None:
        name = next(
            (
                category.category_name
                for category in inventory.list_categories(session)
                if category.category_id == category_id
            ),
            f"#{category_id}",
        )
        filters.append(("Kategori", name))
    if stock_state is not None:
        filters.append(("Stok durumu", _label(STOCK_STATE_LABELS, stock_state) or ""))
    return Report(
        key="stok-durumu",
        title="Stok Durumu Raporu",
        columns=[
            Column("Ürün", width=2.2),
            Column("Seri no", width=1.1),
            Column("Kategori", width=1.3),
            Column("Stok", "number", 0.7),
            Column("Min. stok", "number", 0.8),
            Column("Arızalı", "number", 0.7),
            Column("Birim", width=0.6),
            Column("Stok durumu", width=1.0),
            Column("Durum", width=0.7),
        ],
        rows=[
            [
                item["name"],
                item["serial_no"],
                item["category"]["category_name"],
                item["stock_qty"],
                item["min_stock"],
                item["faulty_qty"],
                item["unit"],
                _label(STOCK_STATE_LABELS, item["stock_state"]),
                _label(EQUIPMENT_STATUS_LABELS, item["status"]),
            ]
            for item in items
        ],
        filters=filters,
        total=total,
    )


# --- Stok Hareketleri --------------------------------------------------------------------------


def stock_movements(
    session: Session,
    *,
    date_from: date | None = None,
    date_to: date | None = None,
    equipment_id: int | None = None,
    movement_type: MovementType | None = None,
) -> Report:
    """FR-39, FR-40: movements in a date range, by product and type, newest first."""
    _check_range(date_from, date_to)
    filters = _range_filter(date_from, date_to)
    if equipment_id is not None:
        filters.append(("Ürün", inventory.get_equipment(session, equipment_id).name))
    if movement_type is not None:
        filters.append(("Hareket türü", _label(MOVEMENT_TYPE_LABELS, movement_type) or ""))
    items, total = _all_items(
        lambda params: inventory.list_movements(
            session,
            params,
            equipment_id=equipment_id,
            movement_type=movement_type,
            date_from=date_from,
            date_to=date_to,
        )
    )
    return Report(
        key="stok-hareketleri",
        title="Stok Hareketleri Raporu",
        columns=[
            Column("Tarih", "datetime", 1.1),
            Column("Ürün", width=1.8),
            Column("Hareket türü", width=1.2),
            Column("Miktar", width=0.8),
            Column("Kullanıcı", width=1.2),
            Column("Not", width=2.2),
        ],
        rows=[
            [
                item["movement_date"],
                item["equipment_name"],
                _label(MOVEMENT_TYPE_LABELS, item["movement_type"]),
                signed_quantity(item),
                item["user_name"],
                item["note"],
            ]
            for item in items
        ],
        filters=filters,
        total=total,
    )


# --- Zimmetler (ekipman kullanımı) -------------------------------------------------------------


def equipment_usage(
    session: Session,
    *,
    date_from: date | None = None,
    date_to: date | None = None,
    person_id: int | None = None,
    status: AssignmentStatus | None = None,
) -> Report:
    """FR-39, FR-40: assignments in a date range, by person and status."""
    _check_range(date_from, date_to)
    filters = _range_filter(date_from, date_to)
    if person_id is not None:
        person = assignments.get_person_assignments(session, person_id)["person"]
        filters.append(("Kişi", person.full_name))
    if status is not None:
        filters.append(("Durum", _label(ASSIGNMENT_STATUS_LABELS, status) or ""))
    items, total = _all_items(
        lambda params: assignments.list_assignments(
            session,
            params,
            status=status,
            person_id=person_id,
            date_from=date_from,
            date_to=date_to,
        )
    )
    return Report(
        key="zimmetler",
        title="Zimmet Raporu",
        columns=[
            Column("Kişi", width=1.5),
            Column("Ürün", width=1.8),
            Column("Seri no", width=1.0),
            Column("Miktar", "number", 0.7),
            Column("Açık", "number", 0.6),
            Column("Veriliş", "date", 0.9),
            Column("Son iade", "date", 0.9),
            Column("İade", "date", 0.9),
            Column("Durum", width=0.8),
        ],
        rows=[
            [
                item["person"]["full_name"],
                item["equipment"]["name"],
                item["equipment"]["serial_no"],
                item["quantity"],
                item["open_qty"],
                item["issue_date"],
                item["due_date"],
                item["return_date"],
                _label(ASSIGNMENT_STATUS_LABELS, item["status"]),
            ]
            for item in items
        ],
        filters=filters,
        total=total,
    )


# --- Bakım -------------------------------------------------------------------------------------


def maintenance_records(
    session: Session,
    *,
    date_from: date | None = None,
    date_to: date | None = None,
    facility_id: int | None = None,
) -> Report:
    """FR-39, FR-40: maintenance and repair records in a date range, by facility."""
    _check_range(date_from, date_to)
    filters = _range_filter(date_from, date_to)
    if facility_id is not None:
        filters.append(("Saha", facilities.get_facility_detail(session, facility_id)["name"]))
    items, total = _all_items(
        lambda params: maintenance.list_records(
            session, params, facility_id=facility_id, date_from=date_from, date_to=date_to
        )
    )
    type_labels = {
        _code(code): label for code, label in maintenance.MAINTENANCE_TYPE_LABELS.items()
    }
    return Report(
        key="bakim",
        title="Bakım Raporu",
        columns=[
            Column("Tarih", "date", 0.8),
            Column("Saha / Ekipman", width=1.7),
            Column("Hedef", width=0.7),
            Column("Bakım türü", width=1.1),
            Column("Süre (dk)", "number", 0.7),
            Column("Yapan", width=1.2),
            Column("Malzeme", width=1.4),
            Column("Not", width=2.0),
        ],
        rows=[
            [
                item["maintenance_date"],
                item["facility_name"]
                or (
                    f"{item['equipment_name']} ({item['serial_no']})"
                    if item["serial_no"]
                    else item["equipment_name"]
                ),
                "Saha" if item["facility_name"] else "Ekipman",
                _label(type_labels, item["maintenance_type"]),
                item["duration_min"],
                item["performed_by_name"],
                item["materials_used"],
                item["notes"],
            ]
            for item in items
        ],
        filters=filters,
        total=total,
    )


# --- Randevular and Abonelikler (P3-L5, Hussam) ------------------------------------------------
# The providers return every matching row, so the screen's pages are cut here.


def _page[ItemT](items: Sequence[ItemT], params: PageParams) -> Page[ItemT]:
    return Page(
        items=items[params.offset : params.offset + params.page_size],
        total=len(items),
        page=params.page,
        page_size=params.page_size,
    )


def _reservation_items(
    session: Session, filters: reservations.ReservationReportFilters
) -> list[ReservationReportItem]:
    _check_range(filters.date_from, filters.date_to)
    return [
        ReservationReportItem(**asdict(row))
        for row in reservations.list_for_report(session, filters)
    ]


def list_reservations(
    session: Session, params: PageParams, filters: reservations.ReservationReportFilters
) -> Page[ReservationReportItem]:
    return _page(_reservation_items(session, filters), params)


def reservation_report(session: Session, filters: reservations.ReservationReportFilters) -> Report:
    """Reservations in a date range, by area and status, earliest first."""
    items = _reservation_items(session, filters)
    shown = _range_filter(filters.date_from, filters.date_to)
    if filters.facility_id is not None:
        shown.append(("Alan", facilities.get_facility(session, filters.facility_id).name))
    if filters.status is not None:
        shown.append(("Durum", _label(RESERVATION_STATUS_LABELS, filters.status) or ""))
    return Report(
        key="randevular",
        title="Randevu Raporu",
        columns=[
            Column("Alan", width=1.6),
            Column("Üye", width=1.6),
            Column("Başlangıç", "datetime", 1.0),
            Column("Bitiş", "datetime", 1.0),
            Column("Durum", width=0.8),
        ],
        rows=[
            [
                item.facility_name,
                item.member_name,
                item.starts_at,
                item.ends_at,
                _label(RESERVATION_STATUS_LABELS, item.status),
            ]
            for item in items[:EXPORT_LIMIT]
        ],
        filters=shown,
        total=len(items),
    )


def _subscription_rows(
    session: Session, filters: subscriptions.SubscriptionReportFilters
) -> list[subscriptions.SubscriptionReportRow]:
    _check_range(filters.ends_from, filters.ends_to, "ends_from")
    return subscriptions.list_for_report(session, filters)


def _subscription_items(
    session: Session, rows: Sequence[subscriptions.SubscriptionReportRow]
) -> list[SubscriptionReportItem]:
    names = {
        facility_id: facilities.get_facility(session, facility_id).name
        for facility_id in {row.facility_id for row in rows if row.facility_id is not None}
    }
    return [
        SubscriptionReportItem(**asdict(row), facility_name=names.get(row.facility_id))
        for row in rows
    ]


def list_subscriptions(
    session: Session, params: PageParams, filters: subscriptions.SubscriptionReportFilters
) -> Page[SubscriptionReportItem]:
    page = _page(_subscription_rows(session, filters), params)
    return Page[SubscriptionReportItem](
        items=_subscription_items(session, page.items),
        total=page.total,
        page=page.page,
        page_size=page.page_size,
    )


def subscription_report(
    session: Session, filters: subscriptions.SubscriptionReportFilters
) -> Report:
    """Subscriptions by type, state, payment status and end date, earliest end first."""
    rows = _subscription_rows(session, filters)
    shown = [
        (name, _label(labels, value) or "")
        for name, labels, value in (
            ("Tür", SUBSCRIPTION_TYPE_LABELS, filters.subscription_type),
            ("Durum", SUBSCRIPTION_STATE_LABELS, filters.state),
            ("Ödeme", PAYMENT_STATUS_LABELS, filters.payment_status),
        )
        if value is not None
    ] + _range_filter(filters.ends_from, filters.ends_to, "Bitiş tarihi")
    return Report(
        key="abonelikler",
        title="Abonelik Raporu",
        columns=[
            Column("Üye", width=1.6),
            Column("Tür", width=1.0),
            Column("Alan", width=1.4),
            Column("Başlangıç", "date", 0.9),
            Column("Bitiş", "date", 0.9),
            Column("Kalan saat", "number", 0.8),
            Column("Durum", width=0.8),
            Column("Ödeme", width=1.1),
        ],
        rows=[
            [
                item.member_name,
                _label(SUBSCRIPTION_TYPE_LABELS, item.subscription_type),
                item.facility_name,
                item.starts_on,
                item.ends_on,
                item.remaining_hours,
                _label(SUBSCRIPTION_STATE_LABELS, item.state),
                _label(PAYMENT_STATUS_LABELS, item.payment_status),
            ]
            for item in _subscription_items(session, rows[:EXPORT_LIMIT])
        ],
        filters=shown,
        total=len(rows),
    )


# --- Ödemeler (#175) ---------------------------------------------------------------------------


def payment_report(session: Session, filters: subscriptions.PaymentFilters) -> Report:
    """The Ödemeler page with its filters, late ones first."""
    items, total = _all_items(
        lambda params: subscriptions.payment_overview(session, params, filters)
    )
    shown: list[tuple[str, str]] = []
    if filters.q:
        shown.append(("Arama", filters.q))
    if filters.state is not None:
        shown.append(("Ödeme", _label(PAYMENT_STATE_LABELS, filters.state) or ""))
    if filters.plan_id is not None:
        shown.append(("Plan", subscriptions.get_plan_name(session, filters.plan_id)))
    shown += _range_filter(filters.starts_from, filters.starts_to, "Başlangıç")
    return Report(
        key="odemeler",
        title="Ödeme Raporu",
        columns=[
            Column("Üye", width=1.5),
            Column("Telefon", width=1.1),
            Column("Plan", width=1.5),
            Column("Başlangıç", "date", 0.9),
            Column("Bitiş", "date", 0.9),
            Column("Fiyat", "money", 1.0),
            Column("Ödenen", "money", 1.0),
            Column("Kalan", "money", 1.0),
            Column("Durum", width=1.1),
            Column("Son ödeme", "datetime", 1.1),
            Column("Yöntem", width=0.7),
        ],
        rows=[
            [
                item.member_name,
                item.member_phone,
                item.plan_name or _label(SUBSCRIPTION_TYPE_LABELS, item.subscription_type),
                item.starts_on,
                item.ends_on,
                item.price,
                item.paid_total,
                item.remaining_amount,
                _label(PAYMENT_STATE_LABELS, item.payment_state),
                item.last_paid_at,
                item.last_method and subscriptions.METHOD_LABELS[item.last_method],
            ]
            for item in items
        ],
        filters=shown,
        total=total,
    )


# --- Tahsilat (#182) ---------------------------------------------------------------------------

MONTHS = (
    *("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran"),
    *("Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"),
)


def _collection_items(session: Session) -> list[CollectionReportItem]:
    return [
        CollectionReportItem(
            month=row.month,
            cash=row.methods[PaymentMethod.NAKIT],
            card=row.methods[PaymentMethod.KART],
            transfer=row.methods[PaymentMethod.HAVALE],
            collected=row.collected,
            outstanding=row.outstanding,
        )
        for row in subscriptions.monthly_collections(session)
    ]


def list_collections(session: Session, params: PageParams) -> Page[CollectionReportItem]:
    return _page(_collection_items(session), params)


def collection_report(session: Session) -> Report:
    """One row per month, newest first, with the total of all months at the end."""
    items = _collection_items(session)
    rows: list[list[Any]] = [
        [
            f"{MONTHS[item.month.month - 1]} {item.month.year}",
            item.cash,
            item.card,
            item.transfer,
            item.collected,
            item.outstanding,
        ]
        for item in items
    ]
    if rows:
        rows.append(["Toplam", *(sum(column) for column in list(zip(*rows, strict=True))[1:])])
    return Report(
        key="tahsilat",
        title="Aylık Tahsilat Raporu",
        columns=[
            Column("Ay", width=1.2),
            Column("Nakit", "money"),
            Column("Kart", "money"),
            Column("Havale", "money"),
            Column("Toplam tahsilat", "money", 1.2),
            Column("Kalan alacak", "money", 1.2),
        ],
        rows=rows,
        total=len(items),
    )
