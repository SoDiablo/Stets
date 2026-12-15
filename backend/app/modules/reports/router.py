"""Reports (preview and PDF/Excel export) - API router.

Owner: Kusai (SoDiablo). UI-4 (#96): the export of FR-41.

Paths: /reports/{report_type}/export (api-contracts 3, 3.2). The filters are those of the
Raporlar screen and its list endpoints; the roles are the readers of those lists
(Stok Durumu, Stok Hareketleri, Zimmetler: Yönetici and Depo Sorumlusu; Bakım: Yönetici and
Teknik Personel). Read only: nothing is written, not even an audit row.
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
from app.core.rbac import require_roles
from app.modules.reports import export, service
from app.modules.reports.service import AssignmentStatus, ExportFormat, MovementType, StockState

router = APIRouter(prefix="/reports", tags=["Raporlar"])

stock_readers = require_roles(RoleName.YONETICI, RoleName.DEPO_SORUMLUSU)
maintenance_readers = require_roles(RoleName.YONETICI, RoleName.TEKNIK_PERSONEL)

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
