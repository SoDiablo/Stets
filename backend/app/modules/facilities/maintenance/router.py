"""Maintenance (plans and records) — API router.

Owner: Hilana (hilananassar). Filled by: M2-HIL-02 (plans), M2-HIL-03 (records).

Paths: /maintenance-plans, /maintenance-records (api-contracts §6). This module serves several
resources, so the router has no common prefix: write the full path on each endpoint.
Registered in app/main.py — do not edit main.py; add endpoints only in this file.
Every endpoint declares require_roles(...) or current_user (system-architecture §5).
No DELETE: plans are deactivated, maintenance records are never deleted (BR-15).
"""

from typing import Any

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import RoleName, User
from app.core.pagination import Page, PageParams, page_params
from app.core.rbac import require_roles
from app.modules.facilities.maintenance import service
from app.modules.facilities.maintenance.models import MaintenanceType
from app.modules.facilities.maintenance.schemas import (
    MaintenancePlanCreate,
    MaintenancePlanOut,
    MaintenancePlanUpdate,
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
        "`is_active=false` planı pasife alır; planlar silinmez. Yalnız Teknik Personel."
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
