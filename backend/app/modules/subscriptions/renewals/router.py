"""/subscriptions/{id}/renewal — the renewal of a subscription (P3-L3, #127). Owner: Lina.

Üye only for their own subscription (another member's gives 404, not 403, so ids are not
revealed); Yönetici and Teknik Personel for any member (#180); Depo Sorumlusu gets 403.
No DELETE (team policy). The member sees the result on GET /me/subscriptions
(member_panel): `renewal_requested` on the old period, and the new period with
"Ödeme bekleniyor".
"""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import RoleName, User
from app.core.rbac import require_roles
from app.modules.subscriptions.renewals import service
from app.modules.subscriptions.renewals.schemas import RenewalOut

router = APIRouter(tags=["Abonelikler"])

may_renew = require_roles(RoleName.UYE, RoleName.YONETICI, RoleName.TEKNIK_PERSONEL)


@router.post(
    "/subscriptions/{subscription_id}/renewal",
    response_model=RenewalOut,
    status_code=status.HTTP_201_CREATED,
    summary="Aboneliği yenile",
    description=(
        "Üye kendi aboneliğinin, Yönetici veya Teknik Personel bir üyenin aboneliğinin bir "
        "sonraki dönemini açar; yeni dönem 'Ödeme bekleniyor' "
        "olarak açılır. Bitişe 5 gün kala açılır, ek süre sonuna kadar sürer. Aynı abonelik "
        "için ikinci talep ve kapanmış abonelik 409 döner. Sabit saat aboneliğinde yeni dönemin "
        "randevuları da aynı işlemde açılır; bir tarih doluysa hiçbiri açılmaz (409)."
    ),
    responses={401: {}, 403: {}, 404: {}, 409: {}},
)
def request_renewal(
    subscription_id: int,
    user: User = Depends(may_renew),
    session: Session = Depends(get_db),
) -> RenewalOut:
    return RenewalOut.model_validate(service.request_renewal(session, user, subscription_id))
