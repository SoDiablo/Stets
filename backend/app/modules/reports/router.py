"""Reports (preview and PDF/Excel export) - API router.

Owner: Kusai (SoDiablo). UI-4 (#96): the export of FR-41.

Paths: /reports/{report_type}/export (api-contracts 3, 3.2); Randevular and Abonelikler (P3-L5)
also have their screen list here, /reports/{report_type}. The filters are those of the
Raporlar screen and its list endpoints; the roles are the readers of those lists
(Stok Durumu, Stok Hareketleri, Zimmetler: Yönetici and Depo Sorumlusu; Bakım, Randevular,
Abonelikler: Yönetici and Teknik Personel). Read only: nothing is written, not even an audit row.
Registered in app/main.py - do not edit main.py; add endpoints only in this file.
Every endpoint declares require_roles(...) or current_user (system-architecture 5).
"""

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import RoleName, User
from app.core.pagination import Page, PageParams, page_params
from app.core.rbac import require_roles
from app.modules.reports import export, service
from app.modules.reports.schemas import (
    CollectionReportItem,
    ReservationReportItem,
    SubscriptionReportItem,
)
from app.modules.reports.service import (
    AssignmentStatus,
    ExportFormat,
    MovementType,
    PaymentFilter,
    PaymentStatus,
    ReservationStatus,
    StockState,
    SubscriptionState,
    SubscriptionType,
)
from app.modules.reservations.service import ReservationReportFilters
from app.modules.subscriptions.service import PaymentFilters, SubscriptionReportFilters

router = APIRouter(prefix="/reports", tags=["Raporlar"])

stock_readers = require_roles(RoleName.YONETICI, RoleName.DEPO_SORUMLUSU)
maintenance_readers = require_roles(RoleName.YONETICI, RoleName.TEKNIK_PERSONEL)
desk_readers = require_roles(RoleName.YONETICI, RoleName.TEKNIK_PERSONEL)

_FORMAT = Query(..., alias="format", description="Dosya biçimi: `pdf` veya `xlsx`.")
_DATE_FROM = Query(None, description="Bu günden itibaren (YYYY-AA-GG, dahil).")
_DATE_TO = Query(None, description="Bu güne kadar (YYYY-AA-GG, dahil).")

FILE_RESPONSES: dict[int | str, dict[str, Any]] = {
    200: {
        "description": "PDF veya Excel dosyası (indirme).",
        "content": {media: {} for media in export.MEDIA_TYPES.values()},
    },
    400: {},
    401: {},
    403: {},
    404: {},
}


def _file(report: service.Report, file_format: ExportFormat) -> Response:
    return Response(
        content=export.render(report, file_format),
        media_type=export.MEDIA_TYPES[file_format],
        headers={
            "Content-Disposition": f'attachment; filename="{export.file_name(report, file_format)}"'
        },
    )


@router.get(
    "/stock-status/export",
    response_class=Response,
    summary="Stok durumu raporunu indir",
    description=(
        "Ürünlerin stok, minimum stok, arızalı miktar ve durumları; PDF veya Excel (FR-39, "
        "FR-41). Süzgeçler Ürün / Stok Listesi ile aynıdır: `q`, `category_id`, `stock_state`."
    ),
    responses=FILE_RESPONSES,
)
def export_stock_status(
    file_format: ExportFormat = _FORMAT,
    q: str | None = Query(None, max_length=120, description="Ürün veya kategori adında ara."),
    category_id: int | None = Query(None, gt=0, description="Kategori."),
    stock_state: StockState | None = Query(None, description="YETERLI, DUSUK veya TUKENDI."),
    _user: User = Depends(stock_readers),
    session: Session = Depends(get_db),
) -> Response:
    report = service.stock_status(session, q=q, category_id=category_id, stock_state=stock_state)
    return _file(report, file_format)


@router.get(
    "/stock-movements/export",
    response_class=Response,
    summary="Stok hareketleri raporunu indir",
    description=(
        "Tarih aralığındaki stok hareketleri, en yenisi önce; PDF veya Excel (FR-39 - FR-41). "
        "Süzgeçler: `date_from`, `date_to`, `equipment_id`, `movement_type`."
    ),
    responses=FILE_RESPONSES,
)
def export_stock_movements(
    file_format: ExportFormat = _FORMAT,
    date_from: date | None = _DATE_FROM,
    date_to: date | None = _DATE_TO,
    equipment_id: int | None = Query(None, gt=0, description="Ürün."),
    movement_type: MovementType | None = Query(None, description="Hareket türü kodu."),
    _user: User = Depends(stock_readers),
    session: Session = Depends(get_db),
) -> Response:
    report = service.stock_movements(
        session,
        date_from=date_from,
        date_to=date_to,
        equipment_id=equipment_id,
        movement_type=movement_type,
    )
    return _file(report, file_format)


@router.get(
    "/equipment-usage/export",
    response_class=Response,
    summary="Zimmet raporunu indir",
    description=(
        "Tarih aralığındaki zimmetler (ekipman kullanımı); PDF veya Excel (FR-39 - FR-41). "
        "Süzgeçler: `date_from`, `date_to`, `person_id`, `status`."
    ),
    responses=FILE_RESPONSES,
)
def export_equipment_usage(
    file_format: ExportFormat = _FORMAT,
    date_from: date | None = _DATE_FROM,
    date_to: date | None = _DATE_TO,
    person_id: int | None = Query(None, gt=0, description="Kişi."),
    status_filter: AssignmentStatus | None = Query(
        None, alias="status", description="ACIK, GECIKMIS veya KAPANDI."
    ),
    _user: User = Depends(stock_readers),
    session: Session = Depends(get_db),
) -> Response:
    report = service.equipment_usage(
        session, date_from=date_from, date_to=date_to, person_id=person_id, status=status_filter
    )
    return _file(report, file_format)


@router.get(
    "/maintenance/export",
    response_class=Response,
    summary="Bakım raporunu indir",
    description=(
        "Tarih aralığındaki bakım ve onarım kayıtları; PDF veya Excel (FR-39 - FR-41). "
        "Süzgeçler: `date_from`, `date_to`, `facility_id`."
    ),
    responses=FILE_RESPONSES,
)
def export_maintenance(
    file_format: ExportFormat = _FORMAT,
    date_from: date | None = _DATE_FROM,
    date_to: date | None = _DATE_TO,
    facility_id: int | None = Query(None, gt=0, description="Saha."),
    _user: User = Depends(maintenance_readers),
    session: Session = Depends(get_db),
) -> Response:
    report = service.maintenance_records(
        session, date_from=date_from, date_to=date_to, facility_id=facility_id
    )
    return _file(report, file_format)


# --- Randevular and Abonelikler (P3-L5) --------------------------------------------------------


def reservation_filters(
    facility_id: int | None = Query(None, gt=0, description="Alan."),
    date_from: date | None = _DATE_FROM,
    date_to: date | None = _DATE_TO,
    status_filter: ReservationStatus | None = Query(
        None, alias="status", description="AKTIF, IPTAL, ERTELENDI, TAMAMLANDI veya GELMEDI."
    ),
) -> ReservationReportFilters:
    return ReservationReportFilters(
        facility_id=facility_id, date_from=date_from, date_to=date_to, status=status_filter
    )


def subscription_filters(
    subscription_type: SubscriptionType | None = Query(
        None, description="SINIRSIZ, PAKET veya SABIT_SAAT."
    ),
    state: SubscriptionState | None = Query(
        None, description="Bugünkü durum: AKTIF, EK_SURE veya KAPANDI."
    ),
    payment_status: PaymentStatus | None = Query(None, description="ODEME_BEKLENIYOR veya ODENDI."),
    ends_from: date | None = Query(None, description="Bitişi bu gün veya sonrası (YYYY-AA-GG)."),
    ends_to: date | None = Query(None, description="Bitişi bu gün veya öncesi (YYYY-AA-GG)."),
) -> SubscriptionReportFilters:
    return SubscriptionReportFilters(
        subscription_type=subscription_type,
        state=state,
        payment_status=payment_status,
        ends_from=ends_from,
        ends_to=ends_to,
    )


@router.get(
    "/reservations",
    response_model=Page[ReservationReportItem],
    summary="Randevu raporu",
    description="Süzgece uyan randevular, en erken başlayan önce.",
    responses={400: {}, 401: {}, 403: {}},
)
def list_reservations(
    filters: ReservationReportFilters = Depends(reservation_filters),
    params: PageParams = Depends(page_params),
    _user: User = Depends(desk_readers),
    session: Session = Depends(get_db),
) -> Page[ReservationReportItem]:
    return service.list_reservations(session, params, filters)


@router.get(
    "/reservations/export",
    response_class=Response,
    summary="Randevu raporunu indir",
    description="Ekrandaki süzgeçlerle aynı randevular; PDF veya Excel.",
    responses=FILE_RESPONSES,
)
def export_reservations(
    file_format: ExportFormat = _FORMAT,
    filters: ReservationReportFilters = Depends(reservation_filters),
    _user: User = Depends(desk_readers),
    session: Session = Depends(get_db),
) -> Response:
    return _file(service.reservation_report(session, filters), file_format)


@router.get(
    "/subscriptions",
    response_model=Page[SubscriptionReportItem],
    summary="Abonelik raporu",
    description="Süzgece uyan abonelikler, bitişi en yakın olan önce.",
    responses={400: {}, 401: {}, 403: {}},
)
def list_subscriptions(
    filters: SubscriptionReportFilters = Depends(subscription_filters),
    params: PageParams = Depends(page_params),
    _user: User = Depends(desk_readers),
    session: Session = Depends(get_db),
) -> Page[SubscriptionReportItem]:
    return service.list_subscriptions(session, params, filters)


@router.get(
    "/subscriptions/export",
    response_class=Response,
    summary="Abonelik raporunu indir",
    description="Ekrandaki süzgeçlerle aynı abonelikler; PDF veya Excel.",
    responses=FILE_RESPONSES,
)
def export_subscriptions(
    file_format: ExportFormat = _FORMAT,
    filters: SubscriptionReportFilters = Depends(subscription_filters),
    _user: User = Depends(desk_readers),
    session: Session = Depends(get_db),
) -> Response:
    return _file(service.subscription_report(session, filters), file_format)


@router.get(
    "/payments/export",
    response_class=Response,
    summary="Ödeme raporunu indir",
    description="Ödemeler sayfasının süzgeçleriyle aynı abonelikler; PDF veya Excel.",
    responses=FILE_RESPONSES,
)
def export_payments(
    file_format: ExportFormat = _FORMAT,
    q: str | None = Query(None, max_length=100, description="Üye adı, telefon veya e-posta."),
    state: PaymentFilter | None = Query(None, description="Ödeme durumu."),
    plan_id: int | None = Query(None, gt=0, description="Plan."),
    starts_from: date | None = Query(None, description="Başlangıcı bu gün veya sonrası."),
    starts_to: date | None = Query(None, description="Başlangıcı bu gün veya öncesi."),
    _user: User = Depends(desk_readers),
    session: Session = Depends(get_db),
) -> Response:
    filters = PaymentFilters(
        q=q, state=state, plan_id=plan_id, starts_from=starts_from, starts_to=starts_to
    )
    return _file(service.payment_report(session, filters), file_format)


@router.get(
    "/collections",
    response_model=Page[CollectionReportItem],
    summary="Aylık tahsilat raporu",
    description=(
        "Ay ay alınan ödemeler (nakit, kart, havale) ve o ay başlayan açık aboneliklerin kalan "
        "alacağı; en yeni ay önce."
    ),
    responses={401: {}, 403: {}},
)
def list_collections(
    params: PageParams = Depends(page_params),
    _user: User = Depends(desk_readers),
    session: Session = Depends(get_db),
) -> Page[CollectionReportItem]:
    return service.list_collections(session, params)


@router.get(
    "/collections/export",
    response_class=Response,
    summary="Aylık tahsilat raporunu indir",
    description="Ekrandaki ayların tamamı ve toplamı; PDF veya Excel.",
    responses=FILE_RESPONSES,
)
def export_collections(
    file_format: ExportFormat = _FORMAT,
    _user: User = Depends(desk_readers),
    session: Session = Depends(get_db),
) -> Response:
    return _file(service.collection_report(session), file_format)
