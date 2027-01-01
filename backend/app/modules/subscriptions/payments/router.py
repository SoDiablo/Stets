"""/subscriptions/{id}/mark-paid — payment confirmation of P3-L2 (#126). Owner: Lina.

Yönetici and Teknik Personel only (#126: "Yönetici veya Teknik Personel üyenin hesabından durumu
'Ödendi' yapar"); Depo Sorumlusu and Üye get 403. The member sees the status on GET
/me/subscriptions (member_panel). No DELETE and no reversal (team policy, #126 scope).
"""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import RoleName, User
from app.core.rbac import require_roles
from app.modules.subscriptions.payments import service
from app.modules.subscriptions.payments.schemas import PaymentOut

router = APIRouter(tags=["Abonelikler"])

staff = require_roles(RoleName.YONETICI, RoleName.TEKNIK_PERSONEL)


@router.post(
    "/subscriptions/{subscription_id}/mark-paid",
    response_model=PaymentOut,
    summary="Aboneliği ödendi olarak işaretle",
    description=(
        "Üye ödemesini (nakit veya başka yolla) yaptığında durumu 'Ödeme bekleniyor'dan "
        "'Ödendi'ye çevirir; işlemi yapan ve zaman kaydedilir, denetim kaydı yazılır. "
        "Zaten ödenmiş abonelik için 409 döner. Online ödeme yoktur."
    ),
    responses={401: {}, 403: {}, 404: {}, 409: {}},
)
def mark_paid(
    subscription_id: int,
    user: User = Depends(staff),
    session: Session = Depends(get_db),
) -> PaymentOut:
    return PaymentOut.model_validate(service.mark_paid(session, user, subscription_id))
