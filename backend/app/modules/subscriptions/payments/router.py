"""Payments: mark-paid (P3-L2, #126; Lina), payments, corrections and the Ödemeler page (#175).

Yönetici and Teknik Personel only (#126: "Yönetici veya Teknik Personel üyenin hesabından durumu
'Ödendi' yapar"); Depo Sorumlusu and Üye get 403. The member sees the status on GET
/me/subscriptions (member_panel). No DELETE: a mistake is
corrected with a negative row, by Yönetici only.
"""

from datetime import date

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import RoleName, User
from app.core.pagination import Page, PageParams, page_params
from app.core.rbac import require_roles
from app.core.security import do_not_extend_session
from app.modules.subscriptions import service as subscriptions
from app.modules.subscriptions.payments import service
from app.modules.subscriptions.payments.schemas import (
    CorrectionCreate,
    PaymentCreate,
    PaymentOut,
    PaymentOverviewOut,
    PaymentSummaryOut,
)
from app.modules.subscriptions.payments.service import PaymentFilter, PaymentFilters
from app.modules.subscriptions.schemas import SubscriptionDetailOut

router = APIRouter(tags=["Abonelikler"])

staff = require_roles(RoleName.YONETICI, RoleName.TEKNIK_PERSONEL)
manager = require_roles(RoleName.YONETICI)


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


@router.post(
    "/subscriptions/{subscription_id}/payments",
    response_model=SubscriptionDetailOut,
    status_code=status.HTTP_201_CREATED,
    summary="Ödeme kaydet",
    description=(
        "Alınan tutarı ekler; kalan tutardan fazlası 409 döner. Ödeme durumu, denetim kaydı ve "
        "üyenin bildirimi aynı işlemde yazılır."
    ),
    responses={400: {}, 401: {}, 403: {}, 404: {}, 409: {}},
)
def record_payment(
    subscription_id: int,
    body: PaymentCreate,
    user: User = Depends(staff),
    session: Session = Depends(get_db),
) -> SubscriptionDetailOut:
    service.record_payment(session, user, subscription_id, body)
    return subscriptions.get_subscription(session, subscription_id)


@router.post(
    "/subscriptions/{subscription_id}/payments/{payment_id}/correction",
    response_model=SubscriptionDetailOut,
    status_code=status.HTTP_201_CREATED,
    summary="Ödemeyi düzelt (Yönetici)",
    description=(
        "Ödeme değiştirilmez ve silinmez: fark, gerekçesiyle eksi bir kayıt olarak eklenir. "
        "`correct_amount` gerçekten alınan tutardır (0: ödeme geri alınır)."
    ),
    responses={400: {}, 401: {}, 403: {}, 404: {}, 409: {}},
)
def correct_payment(
    subscription_id: int,
    payment_id: int,
    body: CorrectionCreate,
    user: User = Depends(manager),
    session: Session = Depends(get_db),
) -> SubscriptionDetailOut:
    service.correct_payment(session, user, subscription_id, payment_id, body)
    return subscriptions.get_subscription(session, subscription_id)


def payment_filters(
    q: str | None = Query(None, max_length=100, description="Üye adı, telefon veya e-posta."),
    state: PaymentFilter | None = Query(None, description="Ödeme durumu."),
    plan_id: int | None = Query(None, ge=1, description="Plan."),
    starts_from: date | None = Query(None, description="Başlangıcı bu gün veya sonrası."),
    starts_to: date | None = Query(None, description="Başlangıcı bu gün veya öncesi."),
) -> PaymentFilters:
    return PaymentFilters(
        q=q, state=state, plan_id=plan_id, starts_from=starts_from, starts_to=starts_to
    )


# The page repeats both requests by itself every 30 seconds: they do not extend the session.
@router.get(
    "/subscription-payments",
    response_model=Page[PaymentOverviewOut],
    summary="Ödemeler",
    description="Abonelik başına fiyat, ödenen ve kalan tutar; en çok geciken önce.",
    responses={400: {}, 401: {}, 403: {}},
)
def list_payments(
    request: Request,
    filters: PaymentFilters = Depends(payment_filters),
    params: PageParams = Depends(page_params),
    _user: User = Depends(staff),
    session: Session = Depends(get_db),
) -> Page[PaymentOverviewOut]:
    do_not_extend_session(request)
    return service.payment_overview(session, params, filters)


@router.get(
    "/subscription-payments/summary",
    response_model=PaymentSummaryOut,
    summary="Ödeme özeti",
    description="Bugün ve bu ay tahsil edilen, açık aboneliklerin kalan borcu, geciken sayısı.",
    responses={401: {}, 403: {}},
)
def payment_summary(
    request: Request, _user: User = Depends(staff), session: Session = Depends(get_db)
) -> PaymentSummaryOut:
    do_not_extend_session(request)
    return service.payment_summary(session)
