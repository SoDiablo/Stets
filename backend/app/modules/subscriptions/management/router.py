"""Editing, notes, closing and history of a subscription (#175). Owner: Kusai.

Yönetici and Teknik Personel; only Yönetici closes a subscription early. No DELETE. The member's
own history is GET /me/subscription-history (member_panel), without notes and staff names.
"""

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import RoleName, User
from app.core.pagination import Page, PageParams, page_params
from app.core.rbac import require_roles
from app.modules.subscriptions import service as subscriptions
from app.modules.subscriptions.management import history, service
from app.modules.subscriptions.management.schemas import (
    CloseRequest,
    HistoryEvent,
    HistoryKind,
    NoteCreate,
    PriceUpdate,
)
from app.modules.subscriptions.schemas import SubscriptionDetailOut

router = APIRouter(tags=["Abonelikler"])

staff = require_roles(RoleName.YONETICI, RoleName.TEKNIK_PERSONEL)
manager = require_roles(RoleName.YONETICI)


@router.patch(
    "/subscriptions/{subscription_id}/price",
    response_model=SubscriptionDetailOut,
    summary="Aboneliğin fiyatını düzenle",
    description=(
        "Bu dönem ve sonraki dönem için indirim veya özel fiyat. Son fiyatı sunucu hesaplar; "
        "alınan ödemeden düşük fiyat 409 döner. Plan fiyatı değişmez."
    ),
    responses={400: {}, 401: {}, 403: {}, 404: {}, 409: {}},
)
def update_price(
    subscription_id: int,
    body: PriceUpdate,
    user: User = Depends(staff),
    session: Session = Depends(get_db),
) -> SubscriptionDetailOut:
    service.update_price(session, user, subscription_id, body)
    return subscriptions.get_subscription(session, subscription_id)


@router.post(
    "/subscriptions/{subscription_id}/notes",
    response_model=SubscriptionDetailOut,
    status_code=status.HTTP_201_CREATED,
    summary="Not ekle",
    description="Personel notu; üye görmez. Notlar değiştirilmez ve silinmez.",
    responses={400: {}, 401: {}, 403: {}, 404: {}},
)
def add_note(
    subscription_id: int,
    body: NoteCreate,
    user: User = Depends(staff),
    session: Session = Depends(get_db),
) -> SubscriptionDetailOut:
    service.add_note(session, user, subscription_id, body.note)
    return subscriptions.get_subscription(session, subscription_id)


@router.post(
    "/subscriptions/{subscription_id}/close",
    response_model=SubscriptionDetailOut,
    summary="Aboneliği sonlandır (Yönetici)",
    description="Gerekçe zorunludur. Sabit saatin başlamamış randevuları serbest kalır.",
    responses={400: {}, 401: {}, 403: {}, 404: {}, 409: {}},
)
def close_subscription(
    subscription_id: int,
    body: CloseRequest,
    user: User = Depends(manager),
    session: Session = Depends(get_db),
) -> SubscriptionDetailOut:
    service.close_subscription(session, user, subscription_id, body.reason)
    return subscriptions.get_subscription(session, subscription_id)


@router.get(
    "/subscription-history",
    response_model=Page[HistoryEvent],
    summary="Abonelik geçmişi",
    description="Bir aboneliğin veya bir üyenin bütün abonelik olayları, en yeni önce.",
    responses={400: {}, 401: {}, 403: {}, 404: {}},
)
def list_history(
    subscription_id: int | None = Query(None, ge=1, description="Yalnızca bu abonelik."),
    member_user_id: int | None = Query(None, ge=1, description="Üyenin bütün abonelikleri."),
    kind: HistoryKind | None = Query(None, description="ODEME, SAAT, NOT veya DEGISIKLIK."),
    params: PageParams = Depends(page_params),
    _user: User = Depends(staff),
    session: Session = Depends(get_db),
) -> Page[HistoryEvent]:
    return history.list_history(
        session, params, subscription_id=subscription_id, member_user_id=member_user_id, kind=kind
    )
