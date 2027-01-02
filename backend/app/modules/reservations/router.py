"""Reservations — API router (P3-H1–H3). Owner: Hussam.

Booking is for members (only for themselves), Yönetici and Teknik Personel (for a member); Depo
Sorumlusu cannot book (403). The slot table never shows who booked. Equipment requests and their
limits are for Depo Sorumlusu and Yönetici.
"""

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import ForbiddenError
from app.core.models import RoleName, User
from app.core.pagination import Page, PageParams, page_params
from app.core.rbac import require_roles
from app.modules.facilities.facilities import service as facilities
from app.modules.reservations import equipment, fixed_slots, postponement, service
from app.modules.reservations.closure_schemas import ClosureCreate, ClosureCreated, ClosureOut
from app.modules.reservations.models import ReservationStatus
from app.modules.reservations.schemas import (
    BookableArea,
    EquipmentLimitIn,
    EquipmentLimitOut,
    EquipmentOption,
    EquipmentRequestApprove,
    EquipmentRequestOut,
    EquipmentRequestReject,
    MemberBookingInfo,
    ReservationCancelled,
    ReservationCreate,
    ReservationCreated,
    ReservationOut,
    SlotTable,
)
from app.modules.subscriptions import service as subscriptions

router = APIRouter(prefix="/reservations", tags=["Randevular"])

booking_user = require_roles(RoleName.UYE, RoleName.YONETICI, RoleName.TEKNIK_PERSONEL)
desk_staff = require_roles(RoleName.YONETICI, RoleName.TEKNIK_PERSONEL)
stock_staff = require_roles(RoleName.YONETICI, RoleName.DEPO_SORUMLUSU)


def depo_only(user: User = Depends(stock_staff)) -> User:
    """Approving gives a zimmet, which is Depo's job (Proje 2); says so to the Yönetici."""
    if not equipment.may_approve(user):
        raise ForbiddenError(equipment.APPROVE_DEPO_ONLY)
    return user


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
    and_later: bool = Query(False, description="`day` ve sonraki günler."),
    facility_id: int | None = Query(None, gt=0),
    status: ReservationStatus | None = None,
    valid_only: bool = Query(False, description="İptal ve ertelenen randevular hariç."),
    page: PageParams = Depends(page_params),
    _user: User = Depends(desk_staff),
    session: Session = Depends(get_db),
) -> Page[ReservationOut]:
    return service.list_reservations(
        session,
        page,
        day=day,
        and_later=and_later,
        facility_id=facility_id,
        status=status,
        valid_only=valid_only,
    )


@router.get(
    "/members/{member_user_id}",
    response_model=MemberBookingInfo,
    summary="Randevu formundaki üye kartı (personel)",
    description="Telefon, gecikmiş zimmet, açık abonelikler ve kullanılmamış telafi saatleri.",
    responses={401: {}, 403: {}, 404: {}},
)
def member_booking_info(
    member_user_id: int,
    _user: User = Depends(desk_staff),
    session: Session = Depends(get_db),
) -> MemberBookingInfo:
    return service.member_booking_info(session, member_user_id)


@router.post(
    "/{reservation_id}/cancel",
    response_model=ReservationCancelled,
    summary="Randevuyu iptal et (personel)",
    description=(
        "Başlangıca kalan süreye bakılmaz; aktif paketi olan üyenin saat hakkı iade edilir ve "
        "üyeye bildirim gider. Başlamış veya aktif olmayan randevu 409 döner."
    ),
    responses={401: {}, 403: {}, 404: {}, 409: {}},
)
def cancel_reservation(
    reservation_id: int,
    user: User = Depends(desk_staff),
    session: Session = Depends(get_db),
) -> ReservationCancelled:
    return ReservationCancelled(credit_returned=service.cancel(session, user, reservation_id))


# --- Closures (P3-Hi3, #132; owner Hilana) -----------------------------------------------------


@router.post(
    "/closures",
    response_model=ClosureCreated,
    status_code=201,
    summary="Alan kapanışı tanımla",
    description=(
        "Alana kapanış aralığı tanımlar. Aralıkla çakışan aktif randevular (sabit saat dahil) "
        "ertelenir; etkilenen her üyeye bir kez 1 saat telafi hakkı ve bir bildirim gider. "
        "Tek işlemdir. Yönetici ve Teknik Personel."
    ),
    responses={400: {}, 401: {}, 403: {}, 404: {}},
)
def create_closure(
    body: ClosureCreate,
    user: User = Depends(desk_staff),
    session: Session = Depends(get_db),
) -> ClosureCreated:
    result = postponement.close_area(
        session, user, body.facility_id, body.starts_at, body.ends_at, body.reason
    )
    return ClosureCreated(
        closure_id=result.closure_id,
        postponed_count=len(result.postponed_reservation_ids),
    )


@router.get(
    "/closures",
    response_model=Page[ClosureOut],
    summary="Alanın kapanışları",
    description=(
        "Seçilen alanın kapanış kayıtları, en yeni başlangıç önce. Yönetici ve Teknik Personel."
    ),
    responses={400: {}, 401: {}, 403: {}, 404: {}},
)
def list_closures(
    facility_id: int = Query(gt=0, description="Alan."),
    page: PageParams = Depends(page_params),
    _user: User = Depends(desk_staff),
    session: Session = Depends(get_db),
) -> Page[Any]:
    return facilities.list_closures(session, facility_id, page)


# --- Fixed-hour subscriptions (P3-L1, #125; code in fixed_slots.py, owner Lina) -----------------


@router.post(
    "/fixed-subscriptions/preview",
    response_model=list[fixed_slots.SlotCheckOut],
    summary="Sabit saat aboneliğinin tarihlerini ön izle",
    description=(
        "Dönemdeki her hafta için tarih ve varsa engel (geçmiş saat, çalışma saati dışı, saat "
        "dolu, alan kapalı). Hiçbir şey kaydetmez. Yönetici ve Teknik Personel."
    ),
    responses={400: {}, 401: {}, 403: {}, 404: {}},
)
def preview_fixed_subscription(
    body: subscriptions.FixedSlotPeriod,
    _user: User = Depends(desk_staff),
    session: Session = Depends(get_db),
) -> list[fixed_slots.SlotCheckOut]:
    return [fixed_slots.SlotCheckOut.from_check(c) for c in fixed_slots.preview(session, body)]


@router.post(
    "/fixed-subscriptions",
    response_model=fixed_slots.FixedSubscriptionCreated,
    status_code=201,
    summary="Sabit saat aboneliği aç",
    description=(
        "Aboneliği ve dönemin ileride kalan her haftasının randevusunu tek işlemde oluşturur: ya "
        "hepsi ya hiçbiri. Dolu tarih varsa 409 ve tarihler listelenir. Yönetici ve Teknik "
        "Personel."
    ),
    responses={400: {}, 401: {}, 403: {}, 404: {}, 409: {}},
)
def create_fixed_subscription(
    body: subscriptions.FixedSubscriptionCreate,
    user: User = Depends(desk_staff),
    session: Session = Depends(get_db),
) -> fixed_slots.FixedSubscriptionCreated:
    subscription_id, ids = fixed_slots.create_fixed_subscription(session, user, body)
    return fixed_slots.FixedSubscriptionCreated(
        subscription_id=subscription_id, reservation_count=len(ids)
    )


# --- Equipment (P3-H3) ----------------------------------------------------------------------------


@router.get(
    "/areas/{facility_id}/equipment",
    response_model=list[EquipmentOption],
    summary="Randevuyla istenebilen ekipman ve azami adetleri",
    responses={401: {}, 403: {}, 404: {}},
)
def list_equipment_options(
    facility_id: int,
    _user: User = Depends(booking_user),
    session: Session = Depends(get_db),
) -> list[EquipmentOption]:
    return equipment.list_options(session, facility_id)


@router.get(
    "/equipment-limits",
    response_model=list[EquipmentLimitOut],
    summary="Alan türüne göre azami ekipman adetleri",
    responses={401: {}, 403: {}},
)
def list_equipment_limits(
    _user: User = Depends(stock_staff), session: Session = Depends(get_db)
) -> list[EquipmentLimitOut]:
    return equipment.list_limits(session)


@router.post(
    "/equipment-limits",
    response_model=EquipmentLimitOut,
    summary="Azami adet ekle veya değiştir",
    responses={400: {}, 401: {}, 403: {}, 404: {}},
)
def set_equipment_limit(
    body: EquipmentLimitIn,
    user: User = Depends(stock_staff),
    session: Session = Depends(get_db),
) -> EquipmentLimitOut:
    return equipment.set_limit(session, user, body)


@router.get(
    "/equipment-requests",
    response_model=Page[EquipmentRequestOut],
    summary="Ekipman talepleri (Depo)",
    description="`open_only`: bekleyenler ve notu henüz incelenmemiş atanmış talepler.",
    responses={401: {}, 403: {}},
)
def list_equipment_requests(
    open_only: bool = True,
    page: PageParams = Depends(page_params),
    user: User = Depends(stock_staff),
    session: Session = Depends(get_db),
) -> Page[EquipmentRequestOut]:
    return equipment.list_requests(session, user, page, open_only=open_only)


@router.post(
    "/equipment-requests/{request_id}/approve",
    status_code=204,
    summary="Talebi onayla veya adedini değiştir",
    description="Yalnızca Depo Sorumlusu. Zimmet kuralları geçerlidir: stok (BR-04), gecikmiş "
    "zimmet (BR-09), azami adet.",
    responses={400: {}, 401: {}, 403: {}, 404: {}, 409: {}},
)
def approve_equipment_request(
    request_id: int,
    body: EquipmentRequestApprove,
    user: User = Depends(depo_only),
    session: Session = Depends(get_db),
) -> None:
    equipment.approve(session, user, request_id, body.quantity)


@router.post(
    "/equipment-requests/{request_id}/reject",
    status_code=204,
    summary="Talebi gerekçeyle reddet",
    responses={400: {}, 401: {}, 403: {}, 404: {}, 409: {}},
)
def reject_equipment_request(
    request_id: int,
    body: EquipmentRequestReject,
    user: User = Depends(stock_staff),
    session: Session = Depends(get_db),
) -> None:
    equipment.reject(session, user, request_id, body.reason)
