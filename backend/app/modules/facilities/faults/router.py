"""Faults (reports, transitions, scrap, unusable equipment) — API router.

Owner: Hilana (hilananassar). Filled by: [F5] #21 (M2-HIL-05), [F6] #22 (repair, M2-HIL-06).

Paths: /faults (api-contracts §6). Registered in app/main.py — do not edit main.py.
Every endpoint declares require_roles(...) or staff_user (system-architecture §5).
No DELETE: fault reports are kept (team policy P-04). Scrap request/approval and the unusable
equipment list are postponed in the MVP (MVP_PLAN §2).
"""

from typing import Any

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import RoleName, User
from app.core.pagination import Page, PageParams, page_params
from app.core.rbac import require_roles, staff_user
from app.modules.facilities.faults import service
from app.modules.facilities.faults.models import FaultSeverity, FaultStatus
from app.modules.facilities.faults.schemas import (
    FaultCreate,
    FaultOut,
    FaultTarget,
    FaultTransition,
    ScrapRequestCreate,
    ScrapRequestDecision,
    ScrapRequestOut,
    UnusableEquipmentOut,
)

router = APIRouter(prefix="/faults", tags=["Arıza Takibi"])

# FR-34: Teknik Personel inspects and repairs faults and asks for scraps.
teknik = require_roles(RoleName.TEKNIK_PERSONEL)
# P3-L4 (#128, SRS v2.0): the Depo Sorumlusu approves or rejects scrap requests (no longer the
# Yönetici). The Yönetici keeps read access to the request list.
scrap_deciders = require_roles(RoleName.DEPO_SORUMLUSU)
scrap_readers = require_roles(RoleName.DEPO_SORUMLUSU, RoleName.YONETICI)


@router.get(
    "",
    response_model=Page[FaultOut],
    summary="Arızaları listele",
    description=(
        "Arıza kayıtları, en yenisi önce (FR-34). Süzgeçler: `status`, `severity`, `target` "
        "(EKIPMAN veya SAHA), `facility_id`, `equipment_id`. Tüm roller."
    ),
    responses={400: {}, 401: {}},
)
def list_faults(
    status_filter: FaultStatus | None = Query(None, alias="status", description="Durum kodu."),
    open_only: bool = Query(False, description="Çözülmemiş ve hurdaya ayrılmamış arızalar."),
    severity: FaultSeverity | None = Query(None, description="Öncelik kodu."),
    target: FaultTarget | None = Query(None, description="EKIPMAN veya SAHA."),
    facility_id: int | None = Query(None, gt=0, description="Yalnız bu sahanın arızaları."),
    equipment_id: int | None = Query(None, gt=0, description="Yalnız bu ekipmanın arızaları."),
    sort: str | None = Query(None, description="Sıralama, ör. `-reported_at`, `severity`."),
    page: PageParams = Depends(page_params),
    _user: User = Depends(staff_user),
    session: Session = Depends(get_db),
) -> Page[Any]:
    return service.list_faults(
        session,
        page,
        status=status_filter,
        open_only=open_only,
        severity=severity,
        target=target,
        facility_id=facility_id,
        equipment_id=equipment_id,
        sort=sort,
    )


@router.get(
    "/unusable-equipment",
    response_model=Page[UnusableEquipmentOut],
    summary="Kullanılamaz ekipmanları listele",
    description="Arızalı, hurdaya ayrılmış veya pasif ekipmanları listeler (FR-37).",
)
def list_unusable_equipment(
    q: str | None = Query(None, max_length=120),
    category_id: int | None = Query(None, gt=0),
    status_filter: str | None = Query(None, alias="status"),
    reason: str | None = Query(None),
    sort: str = Query("name"),
    page: PageParams = Depends(page_params),
    _user: User = Depends(staff_user),
    session: Session = Depends(get_db),
) -> Page[Any]:
    return service.list_unusable_equipment(
        session,
        page,
        q=q,
        category_id=category_id,
        status=status_filter,
        reason=reason,
        sort=sort,
    )


@router.post(
    "",
    response_model=FaultOut,
    status_code=status.HTTP_201_CREATED,
    summary="Arıza bildir",
    description=(
        "Ekipman **veya** saha için arıza bildirir: açıklama, öncelik (Düşük/Orta/Yüksek); "
        "ekipman arızasında etkilenen miktar zorunludur (FR-33). Depodaki ekipmanın arızalı "
        "miktarı kullanılabilir stoktan arızalı stoğa geçer (FR-35, BR-10); kullanılabilir stok "
        "yetmezse 409 BR-01. Tüm roller. Yanıt arıza numarasını (`fault_id`) içerir."
    ),
    responses={400: {}, 401: {}, 404: {}, 409: {}},
)
def report_fault(
    body: FaultCreate, user: User = Depends(staff_user), session: Session = Depends(get_db)
) -> dict[str, Any]:
    return service.report_fault(session, user, body)


@router.post(
    "/{fault_id}/scrap-requests",
    response_model=ScrapRequestOut,
    status_code=status.HTTP_201_CREATED,
    summary="Hurda talebi gönder",
    description=(
        "Onarılamayan ekipman arızası için hurda talebi açar: miktar ve gerekçe (FR-36). "
        "Arıza başına tek bekleyen talep olabilir; miktar arızanın kapsadığı arızalı miktarı "
        "aşamaz (409). Yalnız Teknik Personel."
    ),
    responses={401: {}, 403: {}, 404: {}, 409: {}},
)
def request_scrap(
    fault_id: int,
    body: ScrapRequestCreate,
    user: User = Depends(teknik),
    session: Session = Depends(get_db),
) -> dict[str, Any]:
    return service.create_scrap_request(session, user, fault_id, body)


@router.get(
    "/scrap-requests",
    response_model=list[ScrapRequestOut],
    summary="Hurda taleplerini listele",
    description=(
        "Hurda talepleri, en yenisi önce; talep eden ve karar veren kullanıcının adıyla. "
        "`status` ile süzülür (BEKLIYOR, ONAYLANDI, REDDEDILDI). Depo Sorumlusu ve Yönetici "
        "(Yönetici yalnız görüntüler)."
    ),
    responses={401: {}, 403: {}},
)
def list_scrap_requests(
    status_filter: str | None = Query(None, alias="status"),
    _user: User = Depends(scrap_readers),
    session: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    return service.list_scrap_requests(session, status_filter)


@router.post(
    "/scrap-requests/{request_id}/approve",
    response_model=ScrapRequestOut,
    summary="Hurda talebini onayla",
    description=(
        "Bekleyen hurda talebini onaylar: miktar arızalı stoktan kalıcı düşer, arıza Hurda olur "
        "ve bir daha açılamaz (FR-36, BR-14); denetim kaydı yazılır. Yalnız Depo Sorumlusu "
        "(SRS v2.0)."
    ),
    responses={401: {}, 403: {}, 404: {}, 409: {}},
)
def approve_scrap(
    request_id: int,
    body: ScrapRequestDecision = ScrapRequestDecision(),
    user: User = Depends(scrap_deciders),
    session: Session = Depends(get_db),
) -> dict[str, Any]:
    return service.decide_scrap_request(session, user, request_id, True, body.note)


@router.post(
    "/scrap-requests/{request_id}/reject",
    response_model=ScrapRequestOut,
    summary="Hurda talebini reddet",
    description=(
        "Bekleyen hurda talebini gerekçeyle reddeder; stok değişmez, arıza Onarımda kalır ve "
        "aynı miktar yeniden talep edilebilir. Gerekçe zorunludur (400). Yalnız Depo Sorumlusu "
        "(SRS v2.0)."
    ),
    responses={400: {}, 401: {}, 403: {}, 404: {}, 409: {}},
)
def reject_scrap(
    request_id: int,
    body: ScrapRequestDecision = ScrapRequestDecision(),
    user: User = Depends(scrap_deciders),
    session: Session = Depends(get_db),
) -> dict[str, Any]:
    return service.decide_scrap_request(session, user, request_id, False, body.note)


@router.get(
    "/{fault_id}",
    response_model=FaultOut,
    summary="Arıza detayı",
    description="Bir arıza kaydı (FR-34). Tüm roller.",
    responses={401: {}, 404: {}},
)
def get_fault(
    fault_id: int, _user: User = Depends(staff_user), session: Session = Depends(get_db)
) -> dict[str, Any]:
    return service.get_fault(session, fault_id)


@router.post(
    "/{fault_id}/transitions",
    response_model=FaultOut,
    summary="Arıza durumunu ilerlet",
    description=(
        "Arıza akışı: Açık → İncelemede → Onarımda → Çözüldü; her seferinde bir adım (FR-34). "
        "Atlanan veya geri giden adım, Çözüldü ve Hurda kayıtlar 409 (FR-34, BR-14). "
        "Yalnız Teknik Personel."
    ),
    responses={400: {}, 401: {}, 403: {}, 404: {}, 409: {}},
)
def change_status(
    fault_id: int,
    body: FaultTransition,
    user: User = Depends(teknik),
    session: Session = Depends(get_db),
) -> dict[str, Any]:
    return service.change_status(session, user, fault_id, body)
