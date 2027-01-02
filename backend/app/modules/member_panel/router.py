"""Member panel — API router (P3-K2). Owner: Kusai.

Only members; every endpoint works on the logged-in member's own records.
"""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import RoleName, User
from app.core.pagination import Page, PageParams, page_params
from app.core.rbac import require_roles
from app.modules.member_panel import service
from app.modules.member_panel.schemas import CancelResult, MyReservations, MySubscriptions
from app.modules.subscriptions.service import HistoryEvent, HistoryKind

router = APIRouter(prefix="/me", tags=["Üye Paneli"])

member_only = require_roles(RoleName.UYE)


@router.get(
    "/reservations",
    response_model=MyReservations,
    summary="Randevularım",
    description="Yaklaşan randevular (en yakın önce) ve son 50 geçmiş randevu (en yeni önce).",
    responses={401: {}, 403: {}},
)
def list_reservations(
    user: User = Depends(member_only), session: Session = Depends(get_db)
) -> MyReservations:
    return service.list_reservations(session, user)


@router.post(
    "/reservations/{reservation_id}/cancel",
    response_model=CancelResult,
    summary="Randevumu iptal et",
    description=(
        "Başlangıca 6 saatten fazla varsa saat hakkı iade edilir. Başka üyenin randevusu 404, "
        "başlamış veya aktif olmayan randevu 409 döner."
    ),
    responses={401: {}, 403: {}, 404: {}, 409: {}},
)
def cancel_reservation(
    reservation_id: int, user: User = Depends(member_only), session: Session = Depends(get_db)
) -> CancelResult:
    return service.cancel_reservation(session, user, reservation_id)


@router.get(
    "/subscriptions",
    response_model=MySubscriptions,
    summary="Aboneliğim",
    description=(
        "Üyenin açık abonelikleri, fiyat ve ödemeleri, yenileme fiyatı ve kullanılmamış telafi "
        "saatleri."
    ),
    responses={401: {}, 403: {}},
)
def list_subscriptions(
    user: User = Depends(member_only), session: Session = Depends(get_db)
) -> MySubscriptions:
    return service.list_subscriptions(session, user)


@router.get(
    "/subscription-history",
    response_model=Page[HistoryEvent],
    summary="Abonelik geçmişim",
    description="Yalnızca üyenin kendi olayları; personel notu, gerekçe ve personel adı yoktur.",
    responses={401: {}, 403: {}},
)
def list_subscription_history(
    kind: HistoryKind | None = Query(None, description="ODEME, SAAT veya DEGISIKLIK."),
    params: PageParams = Depends(page_params),
    user: User = Depends(member_only),
    session: Session = Depends(get_db),
) -> Page[HistoryEvent]:
    return service.list_subscription_history(session, user, params, kind)
