"""Facilities (definition, status, status history, availability) — API router.

Owner: Hilana (hilananassar). Filled by: M2-HIL-01.

Paths: /facilities (api-contracts §6).
Registered in app/main.py — do not edit main.py; add endpoints only in this file.
Every endpoint declares require_roles(...) or staff_user (system-architecture §5).
Only a never-used facility can be deleted (modules/deletion, #178); others are
closed with the status KAPALI (team policy P-04).
"""

from typing import Any, Literal

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import RoleName, User
from app.core.pagination import Page, PageParams, page_params
from app.core.rbac import require_roles, staff_user
from app.modules.facilities.facilities import service
from app.modules.facilities.facilities.models import AreaType, Facility, FacilityStatus
from app.modules.facilities.facilities.schemas import (
    FacilityCreate,
    FacilityDetailOut,
    FacilityOut,
    FacilityStatusChange,
    FacilityStatusHistoryOut,
    FacilityUpdate,
)

router = APIRouter(prefix="/facilities", tags=["Saha Yönetimi"])

# FR-23, BR-17: only the Yönetici defines facilities; FR-25: Yönetici and Teknik Personel change
# the status.
yonetici = require_roles(RoleName.YONETICI)
status_changers = require_roles(RoleName.YONETICI, RoleName.TEKNIK_PERSONEL)


@router.get(
    "",
    response_model=Page[FacilityOut],
    summary="Sahaları listele",
    description=(
        "Saha ve tesisleri arama (`q`, saha adında), duruma, türe, alan türüne (`area_type`) ve "
        "alan grubuna (`area_group`: SPOR / DESTEK) göre filtreyle listeler "
        "(FR-24). `available_only=true` yalnız Kullanıma Açık sahaları döndürür (FR-26). "
        "Sıralama: `name`, `facility_type`, `status`, `capacity` (azalan için başına `-`)."
    ),
    responses={400: {}, 401: {}},
)
def list_facilities(
    q: str | None = Query(None, max_length=120, description="Saha adında ara."),
    status_filter: FacilityStatus | None = Query(None, alias="status", description="Durum kodu."),
    facility_type: str | None = Query(None, max_length=60, description="Saha türü."),
    area_type: AreaType | None = Query(None, description="Alan türü kodu (P3-Hi1)."),
    area_group: Literal["SPOR", "DESTEK"] | None = Query(
        None, description="SPOR: spor alanları, DESTEK: soyunma odası, duş, ortak alan."
    ),
    available_only: bool = Query(False, description="true: yalnız Kullanıma Açık sahalar."),
    sort: str | None = Query(None, description="Sıralama alanı, ör. `name`, `-capacity`."),
    page: PageParams = Depends(page_params),
    _user: User = Depends(staff_user),
    session: Session = Depends(get_db),
) -> Page[Any]:
    return service.list_facilities(
        session,
        page,
        q=q,
        status=status_filter,
        facility_type=facility_type,
        area_type=area_type,
        area_group=area_group,
        available_only=available_only,
        sort=sort,
    )


@router.post(
    "",
    response_model=FacilityOut,
    status_code=status.HTTP_201_CREATED,
    summary="Saha oluştur",
    description=(
        "Yeni saha veya tesis tanımlar: ad, tür, zemin tipi, konum, kapasite (FR-23). "
        "Alan türü (`area_type`) zorunludur; soyunma odası, duş ve ortak alan bir spor alanına "
        "(`parent_facility_id`) bağlanır (P3-Hi1). `qr_enabled`: QR/turnike girişi açık. "
        "Yalnız Yönetici (BR-17). Yeni saha Kullanıma Açık durumda başlar. Aynı ad varsa "
        "409 CONFLICT; kapasite 0 veya negatifse 400."
    ),
    responses={400: {}, 401: {}, 403: {}, 409: {}},
)
def create_facility(
    body: FacilityCreate, user: User = Depends(yonetici), session: Session = Depends(get_db)
) -> Facility:
    return service.create_facility(session, user, body)


@router.get(
    "/{facility_id}",
    response_model=FacilityDetailOut,
    summary="Saha detayı",
    description=(
        "Sahanın bilgileri ile son bakım tarihi, sonraki planlı bakım tarihi ve açık arıza "
        "sayısı (Saha Detay ekranı, SRS 9.5)."
    ),
    responses={401: {}, 404: {}},
)
def get_facility(
    facility_id: int, _user: User = Depends(staff_user), session: Session = Depends(get_db)
) -> dict[str, Any]:
    return service.get_facility_detail(session, facility_id)


@router.patch(
    "/{facility_id}",
    response_model=FacilityOut,
    summary="Sahayı düzenle",
    description=(
        "Ad, tür, zemin tipi, konum veya kapasite değiştirilir; yalnız gönderilen alanlar "
        "güncellenir (FR-23). Durum buradan değişmez; `POST /facilities/{id}/status` kullanılır. "
        "Yalnız Yönetici (BR-17)."
    ),
    responses={400: {}, 401: {}, 403: {}, 404: {}, 409: {}},
)
def update_facility(
    facility_id: int,
    body: FacilityUpdate,
    user: User = Depends(yonetici),
    session: Session = Depends(get_db),
) -> Facility:
    return service.update_facility(session, user, facility_id, body)


@router.post(
    "/{facility_id}/status",
    response_model=FacilityOut,
    summary="Saha durumunu değiştir",
    description=(
        "Sahanın durumunu gerekçe ile değiştirir; her değişiklik durum geçmişine ve denetim "
        "kaydına yazılır (FR-25). Bakımda veya Arızalı saha, ilgili bakım/arıza kaydı "
        "kapatılmadan Kullanıma Açık yapılamaz (409, BR-12). Yönetici ve Teknik Personel."
    ),
    responses={400: {}, 401: {}, 403: {}, 404: {}, 409: {}},
)
def change_facility_status(
    facility_id: int,
    body: FacilityStatusChange,
    user: User = Depends(status_changers),
    session: Session = Depends(get_db),
) -> Facility:
    return service.change_status(session, user, facility_id, body)


@router.get(
    "/{facility_id}/status-history",
    response_model=Page[FacilityStatusHistoryOut],
    summary="Saha durum geçmişi",
    description=(
        "Sahanın durum değişiklikleri, en yenisi önce: önceki ve yeni durum, gerekçe, "
        "değiştiren kullanıcı ve zaman (FR-25)."
    ),
    responses={400: {}, 401: {}, 404: {}},
)
def list_status_history(
    facility_id: int,
    page: PageParams = Depends(page_params),
    _user: User = Depends(staff_user),
    session: Session = Depends(get_db),
) -> Page[Any]:
    return service.list_status_history(session, facility_id, page)
