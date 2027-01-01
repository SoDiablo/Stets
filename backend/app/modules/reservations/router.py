"""Reservations — API router (P3-H1). Owner: Hussam.

Booking is for members (only for themselves), Yönetici and Teknik Personel (for a member); Depo
Sorumlusu has no access (403). The slot table never shows who booked.
"""

from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import RoleName, User
from app.core.pagination import Page, PageParams, page_params
from app.core.rbac import require_roles
from app.modules.reservations import service
from app.modules.reservations.models import ReservationStatus
from app.modules.reservations.schemas import (
    BookableArea,
    ReservationCancelled,
    ReservationCreate,
    ReservationCreated,
    ReservationOut,
    SlotTable,
)

router = APIRouter(prefix="/reservations", tags=["Randevular"])

booking_user = require_roles(RoleName.UYE, RoleName.YONETICI, RoleName.TEKNIK_PERSONEL)
desk_staff = require_roles(RoleName.YONETICI, RoleName.TEKNIK_PERSONEL)


@router.get(
    "/areas",
    response_model=list[BookableArea],
    summary="Randevu alınabilen alanlar",
    description="Kullanıma açık halı saha, basketbol, tenis ve voleybol alanları.",
    responses={401: {}, 403: {}},
)
def list_areas(
    _user: User = Depends(booking_user), session: Session = Depends(get_db)
) -> list[BookableArea]:
    return service.list_bookable_areas(session)


@router.get(
    "/areas/{facility_id}/slots",
    response_model=SlotTable,
    summary="Haftalık boş/dolu saat tablosu",
    description="`start` gününden başlayarak en fazla 7 gün. Kimin randevusu olduğu gösterilmez.",
    responses={400: {}, 401: {}, 403: {}, 404: {}, 409: {}},
)
def slot_table(
    facility_id: int,
    start: date | None = Query(None, description="İlk gün; boşsa bugün."),
    _user: User = Depends(booking_user),
    session: Session = Depends(get_db),
) -> SlotTable:
    return service.slot_table(session, facility_id, start)


@router.post(
    "",
    response_model=ReservationCreated,
    status_code=201,
    summary="Randevu oluştur",
    description=(
        "Üye yalnızca kendi adına; Yönetici ve Teknik Personel `member_user_id` ile üye adına. "
        "Saat doluysa, alan kapalıysa veya saat hakkı yoksa 409."
    ),
    responses={400: {}, 401: {}, 403: {}, 404: {}, 409: {}},
)
def create_reservation(
    body: ReservationCreate,
    user: User = Depends(booking_user),
    session: Session = Depends(get_db),
) -> ReservationCreated:
    return service.create_reservation(session, user, body)


@router.get(
    "",
    response_model=Page[ReservationOut],
    summary="Randevu listesi (personel)",
    responses={400: {}, 401: {}, 403: {}},
)
def list_reservations(
    day: date | None = Query(None, description="Randevu günü (Europe/Istanbul)."),
    facility_id: int | None = Query(None, gt=0),
    status: ReservationStatus | None = None,
    page: PageParams = Depends(page_params),
    _user: User = Depends(desk_staff),
    session: Session = Depends(get_db),
) -> Page[ReservationOut]:
    return service.list_reservations(session, page, day=day, facility_id=facility_id, status=status)


@router.post(
    "/{reservation_id}/cancel",
    response_model=ReservationCancelled,
    summary="Randevuyu iptal et (personel)",
    description=(
        "Başlangıca kalan süreye bakılmaz; kullanılan saat hakkı her zaman iade edilir ve üyeye "
        "bildirim gider. Başlamış veya aktif olmayan randevu 409 döner."
    ),
    responses={401: {}, 403: {}, 404: {}, 409: {}},
)
def cancel_reservation(
    reservation_id: int,
    user: User = Depends(desk_staff),
    session: Session = Depends(get_db),
) -> ReservationCancelled:
    return ReservationCancelled(credit_returned=service.cancel(session, user, reservation_id))
