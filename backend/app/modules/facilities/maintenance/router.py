"""Maintenance (plans and records) — API router.

Owner: Hilana (hilananassar). Filled by: M2-HIL-02 (plans), M2-HIL-03 (records).

Paths: /maintenance-plans, /maintenance-records (api-contracts §6). This module serves several
resources, so the router has no common prefix: write the full path on each endpoint.
Registered in app/main.py — do not edit main.py; add endpoints only in this file.
Every endpoint declares require_roles(...) or staff_user (system-architecture §5).
No DELETE here (unused plans: modules/deletion, #178); plans are deactivated,
maintenance records are never deleted (BR-15).
"""

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import ForbiddenError
from app.core.models import RoleName, User
from app.core.pagination import Page, PageParams, page_params
from app.core.rbac import require_roles, staff_user
from app.modules.facilities.maintenance import service
from app.modules.facilities.maintenance.models import MaintenanceType
from app.modules.facilities.maintenance.schemas import (
    MaintenancePlanCreate,
    MaintenancePlanOut,
    MaintenancePlanUpdate,
    MaintenanceRecordCreate,
    MaintenanceRecordCreated,
    MaintenanceRecordOut,
)

router = APIRouter(tags=["Bakım & Onarım"])

# FR-27–FR-32: Teknik Personel plans and records maintenance; the Yönetici reads (D-18).
teknik = require_roles(RoleName.TEKNIK_PERSONEL)
readers = require_roles(RoleName.YONETICI, RoleName.TEKNIK_PERSONEL)


# --- Maintenance plans (FR-27, FR-28, BR-11) ----------------------------------------------------


@router.get(
    "/maintenance-plans",
    response_model=Page[MaintenancePlanOut],
    summary="Bakım planlarını listele",
    description=(
        "Sahaların bakım planları; varsayılan sıralama sonraki bakım tarihine göre (FR-27). "
        "Süzgeçler: `facility_id`, `is_active`, `maintenance_type`, `due_within_days` "
        "(sonraki bakımı bugün + n güne kadar olanlar, gecikmişler dahil). `due_state` planın "
        "türetilmiş durumudur: Planlandı, Bakım Yaklaşıyor (3 gün içinde), Bakım Gecikti. "
        "Yönetici ve Teknik Personel."
    ),
    responses={400: {}, 401: {}, 403: {}},
)
def list_plans(
    facility_id: int | None = Query(None, gt=0, description="Yalnız bu sahanın planları."),
    is_active: bool | None = Query(None, description="true: aktif, false: pasif planlar."),
    maintenance_type: MaintenanceType | None = Query(None, description="Bakım türü kodu."),
    due_within_days: int | None = Query(
        None, ge=0, le=365, description="Sonraki bakımı bugün + n güne kadar olan planlar."
    ),
    sort: str | None = Query(None, description="Sıralama alanı, ör. `next_date`, `-period_days`."),
    page: PageParams = Depends(page_params),
    _user: User = Depends(readers),
    session: Session = Depends(get_db),
) -> Page[Any]:
    return service.list_plans(
        session,
        page,
        facility_id=facility_id,
        is_active=is_active,
        maintenance_type=maintenance_type,
        due_within_days=due_within_days,
        sort=sort,
    )


@router.post(
    "/maintenance-plans",
    response_model=MaintenancePlanOut,
    status_code=status.HTTP_201_CREATED,
    summary="Bakım planı oluştur",
    description=(
        "Saha için bakım türü (Biçme, Havalandırma, Gübreleme, Sulama, Çim Ekimi, İlaçlama) ve "
        "periyot (1–365 gün) içeren plan oluşturur (FR-27, BR-11). Son bakım tarihi verilirse "
        "sonraki bakım = son bakım + periyot olarak hesaplanır (FR-28); verilmezse ilk planlı "
        "bakım tarihi (`next_date`) zorunludur. Yalnız Teknik Personel."
    ),
    responses={400: {}, 401: {}, 403: {}, 404: {}},
)
def create_plan(
    body: MaintenancePlanCreate, user: User = Depends(teknik), session: Session = Depends(get_db)
) -> dict[str, Any]:
    return service.create_plan(session, user, body)


@router.patch(
    "/maintenance-plans/{plan_id}",
    response_model=MaintenancePlanOut,
    summary="Bakım planını güncelle",
    description=(
        "Periyot değişirse sonraki bakım tarihi son bakım tarihinden yeniden hesaplanır (FR-28). "
        "`is_active=false` planı pasife alır; kullanılmış plan silinmez. Yalnız Teknik Personel."
    ),
    responses={400: {}, 401: {}, 403: {}, 404: {}},
)
def update_plan(
    plan_id: int,
    body: MaintenancePlanUpdate,
    user: User = Depends(teknik),
    session: Session = Depends(get_db),
) -> dict[str, Any]:
    return service.update_plan(session, user, plan_id, body)


# --- Maintenance records (FR-29, FR-31, FR-32, BR-13, BR-15) ------------------------------------

READ_ALL_RECORDS = (RoleName.YONETICI, RoleName.TEKNIK_PERSONEL)


@router.get(
    "/maintenance-records",
    response_model=Page[MaintenanceRecordOut],
    summary="Bakım kayıtlarını listele",
    description=(
        "Bakım ve onarım geçmişi, en yenisi önce (FR-31). Süzgeçler: `facility_id`, "
        "`equipment_id`, `maintenance_type`, `date_from`, `date_to`. Yönetici ve Teknik "
        "Personel tüm kayıtları görür; Saha Detay ekranı için (`facility_id` ile) her rol bir "
        "sahanın geçmişini okuyabilir."
    ),
    responses={400: {}, 401: {}, 403: {}},
)
def list_records(
    facility_id: int | None = Query(None, gt=0, description="Yalnız bu sahanın kayıtları."),
    equipment_id: int | None = Query(None, gt=0, description="Yalnız bu ekipmanın kayıtları."),
    maintenance_type: str | None = Query(None, max_length=60, description="Bakım türü."),
    date_from: date | None = Query(None, description="Bu tarihten (dahil)."),
    date_to: date | None = Query(None, description="Bu tarihe kadar (dahil)."),
    sort: str | None = Query(None, description="Sıralama, ör. `-maintenance_date`."),
    page: PageParams = Depends(page_params),
    user: User = Depends(staff_user),
    session: Session = Depends(get_db),
) -> Page[Any]:
    if facility_id is None and RoleName(user.role.role_name) not in READ_ALL_RECORDS:
        raise ForbiddenError()
    return service.list_records(
        session,
        page,
        facility_id=facility_id,
        equipment_id=equipment_id,
        maintenance_type=maintenance_type,
        date_from=date_from,
        date_to=date_to,
        sort=sort,
    )


@router.post(
    "/maintenance-records",
    response_model=MaintenanceRecordCreated,
    status_code=status.HTTP_201_CREATED,
    summary="Bakım kaydı ekle",
    description=(
        "Yapılan bakım/onarımı tarih, işlem, kullanılan malzeme, süre ve notlarla kaydeder "
        "(FR-29). Kayıt bir sahaya **veya** bir ekipmana bağlanır; tarih gelecekte olamaz "
        "(400, BR-13). Plana bağlıysa planın son/sonraki bakım tarihleri güncellenir ve "
        "planın bakım uyarıları çözülür; yanıt yeni sonraki tarihi içerir (SRS §8.3). Kayıtlar "
        "düzenlenmez ve silinmez (BR-15). Yalnız Teknik Personel."
    ),
    responses={400: {}, 401: {}, 403: {}, 404: {}},
)
def create_record(
    body: MaintenanceRecordCreate,
    user: User = Depends(teknik),
    session: Session = Depends(get_db),
) -> dict[str, Any]:
    return service.create_record(session, user, body)
