"""Notification center (bell) — API router (P3-K3). Owner: Kusai.

Every role uses these endpoints; the service limits each user to their own notifications and to the
alert types of their role.
"""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import User
from app.core.rbac import staff_user
from app.core.security import current_user, polling_user
from app.modules.notifications import service
from app.modules.notifications.schemas import NotificationList

router = APIRouter(tags=["Bildirimler"])


@router.get(
    "/notifications",
    response_model=NotificationList,
    summary="Bildirimlerim",
    description=(
        "Kullanıcının kendi bildirimleri ile rolünün açık uyarıları (en yeni 50 kayıt) ve toplam "
        "okunmamış sayısı. Zil bu listeyi 60 saniyede bir yeniler; bu istek oturum süresini "
        "uzatmaz."
    ),
    responses={401: {}},
)
def list_notifications(
    user: User = Depends(polling_user), session: Session = Depends(get_db)
) -> NotificationList:
    return service.list_notifications(session, user)


@router.patch(
    "/notifications/read-all",
    status_code=204,
    summary="Tümünü okundu yap",
    description="Kullanıcının bildirimlerini ve rolünün açık uyarılarını okundu yapar.",
    responses={401: {}},
)
def mark_all_read(user: User = Depends(current_user), session: Session = Depends(get_db)) -> None:
    service.mark_all_read(session, user)


@router.patch(
    "/notifications/{notification_id}/read",
    status_code=204,
    summary="Bildirimi okundu yap",
    description="Yalnızca kullanıcının kendi bildirimi; başkasının bildirimi 404 döner.",
    responses={401: {}, 404: {}},
)
def mark_read(
    notification_id: int, user: User = Depends(current_user), session: Session = Depends(get_db)
) -> None:
    service.mark_read(session, user, notification_id)


@router.patch(
    "/alerts/{alert_id}/read",
    status_code=204,
    summary="Uyarıyı okundu yap",
    description=(
        "Rolün gördüğü bir uyarıyı okundu yapar (FR-13). Okundu durumu uyarıyı gören herkes için "
        "ortaktır. Rolün görmediği uyarı 404 döner."
    ),
    responses={401: {}, 403: {}, 404: {}},
)
def mark_alert_read(
    alert_id: int, user: User = Depends(staff_user), session: Session = Depends(get_db)
) -> None:
    service.mark_alert_read(session, user, alert_id)
