"""/subscription-plans (#175). Owner: Kusai. Yönetici and Teknik Personel; no DELETE (Pasif)."""

from datetime import date

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import RoleName, User
from app.core.rbac import require_roles
from app.modules.subscriptions.plans import service
from app.modules.subscriptions.plans.schemas import (
    PlanCreate,
    PlanOrder,
    PlanOut,
    PlanUpdate,
    QuoteOut,
)

router = APIRouter(prefix="/subscription-plans", tags=["Abonelik Planları"])

staff = require_roles(RoleName.YONETICI, RoleName.TEKNIK_PERSONEL)


@router.get(
    "",
    response_model=list[PlanOut],
    summary="Abonelik planları",
    description="Sıralı liste. `offered=true`: yalnızca bugün tanımlanabilecek planlar.",
    responses={401: {}, 403: {}},
)
def list_plans(
    offered: bool = Query(False, description="Yalnızca aktif ve geçerlilik süresi içindekiler."),
    _user: User = Depends(staff),
    session: Session = Depends(get_db),
) -> list[PlanOut]:
    return service.list_plans(session, offered=offered)


@router.post(
    "",
    response_model=PlanOut,
    status_code=status.HTTP_201_CREATED,
    summary="Abonelik planı ekle",
    responses={400: {}, 401: {}, 403: {}},
)
def create_plan(
    body: PlanCreate, user: User = Depends(staff), session: Session = Depends(get_db)
) -> PlanOut:
    return service.create_plan(session, user, body)


@router.patch(
    "/order",
    response_model=list[PlanOut],
    summary="Planların sırasını kaydet",
    responses={400: {}, 401: {}, 403: {}, 409: {}},
)
def reorder(
    body: PlanOrder, user: User = Depends(staff), session: Session = Depends(get_db)
) -> list[PlanOut]:
    return service.reorder(session, user, body.plan_ids)


@router.patch(
    "/{plan_id}",
    response_model=PlanOut,
    summary="Abonelik planını düzenle",
    description=(
        "Yalnızca gönderilen alanlar değişir. Kullanılmış plan silinmez, pasife alınır. "
        "Mevcut aboneliklerin fiyatı değişmez; eski ve yeni fiyat denetim kaydına yazılır."
    ),
    responses={400: {}, 401: {}, 403: {}, 404: {}},
)
def update_plan(
    plan_id: int, body: PlanUpdate, user: User = Depends(staff), session: Session = Depends(get_db)
) -> PlanOut:
    return service.update_plan(session, user, plan_id, body)


@router.get(
    "/{plan_id}/quote",
    response_model=QuoteOut,
    summary="Dönem ve liste fiyatı",
    description="Aylık planda bitiş tarihi hesaplanır; tarih seçilen planda fiyat güne göredir.",
    responses={400: {}, 401: {}, 403: {}, 404: {}},
)
def quote(
    plan_id: int,
    starts_on: date = Query(description="Başlangıç günü."),
    ends_on: date | None = Query(None, description="Aylık planda boş bırakılabilir."),
    _user: User = Depends(staff),
    session: Session = Depends(get_db),
) -> QuoteOut:
    return service.quote(session, plan_id, starts_on, ends_on)
