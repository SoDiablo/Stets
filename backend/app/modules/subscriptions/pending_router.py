"""/subscriptions — staff API of P3-L1 (#125). Owner: Lina.

Yönetici and Teknik Personel only (#125: "Aboneliği Yönetici veya Teknik Personel üyenin hesabına
tanımlar"); Depo Sorumlusu and Üye get 403. No DELETE (team policy). The member's own view is
GET /me/subscriptions (member_panel, P3-K2).

NOT MOUNTED YET. This file becomes `router.py` when it is registered: app/main.py
(MODULE_ROUTERS) and tests/core/test_module_registration.py (EXPECTED_ROUTER_MODULES) are
shared files and wait for Kusai's approval. Under the name `router.py` the registration test
would fail until then, because it finds every router.py on disk. Rename and register in the
same change.
"""

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import RoleName, User
from app.core.pagination import Page, PageParams, page_params
from app.core.rbac import require_roles
from app.modules.subscriptions import service
from app.modules.subscriptions.models import SubscriptionStatus, SubscriptionType
from app.modules.subscriptions.schemas import (
    SubscriptionCreate,
    SubscriptionDetailOut,
    SubscriptionOut,
)

router = APIRouter(tags=["Abonelikler"])

staff = require_roles(RoleName.YONETICI, RoleName.TEKNIK_PERSONEL)


@router.get(
    "/subscriptions",
    response_model=Page[SubscriptionOut],
    summary="Abonelikleri listele",
    description=(
        "Üye adı veya e-postada arama (`q`), üye, tür ve duruma göre filtre; sayfalı liste. "
        "Sıralama: `created_at` (varsayılan, yeniden eskiye), `starts_on`, `ends_on`, "
        "`member_name` (azalan için başına `-`). `period`: tarihlere göre bugünkü konum "
        "(BASLAMADI, GECERLI, EK_SURE, BITTI)."
    ),
    responses={400: {}, 401: {}, 403: {}},
)
def list_subscriptions(
    q: str | None = Query(None, max_length=100, description="Üye adı veya e-posta içinde ara."),
    member_user_id: int | None = Query(None, ge=1, description="Yalnızca bu üyenin abonelikleri."),
    subscription_type: SubscriptionType | None = Query(None, description="Abonelik türü."),
    subscription_status: SubscriptionStatus | None = Query(
        None, alias="status", description="AKTIF veya KAPANDI."
    ),
    sort: str | None = Query(None, description="Sıralama alanı, ör. `ends_on`, `-created_at`."),
    page: PageParams = Depends(page_params),
    _user: User = Depends(staff),
    session: Session = Depends(get_db),
) -> Page[SubscriptionOut]:
    return service.list_subscriptions(
        session,
        page,
        q=q,
        member_user_id=member_user_id,
        subscription_type=subscription_type,
        status=subscription_status,
        sort=sort,
    )


@router.get(
    "/subscriptions/{subscription_id}",
    response_model=SubscriptionDetailOut,
    summary="Abonelik ayrıntısı",
    description="Abonelik, üyenin telafi bakiyesi ve paketin saat hareketleri (yeniden eskiye).",
    responses={401: {}, 403: {}, 404: {}},
)
def get_subscription(
    subscription_id: int,
    _user: User = Depends(staff),
    session: Session = Depends(get_db),
) -> SubscriptionDetailOut:
    return service.get_subscription(session, subscription_id)


@router.post(
    "/subscriptions",
    response_model=SubscriptionDetailOut,
    status_code=status.HTTP_201_CREATED,
    summary="Abonelik tanımla",
    description=(
        "Aktif bir üye hesabına Sınırsız veya Paket abonelik tanımlar. Paket aboneliğin saat "
        "hakkı aynı işlemde saat hareketi olarak yazılır. Ödeme durumu 'Ödeme bekleniyor' "
        "başlar. Sabit saat aboneliği randevularıyla birlikte açılır; bu uç noktadan açılmaz."
    ),
    responses={400: {}, 401: {}, 403: {}},
)
def create_subscription(
    body: SubscriptionCreate,
    user: User = Depends(staff),
    session: Session = Depends(get_db),
) -> SubscriptionDetailOut:
    subscription = service.create_subscription(session, user, body)
    return service.get_subscription(session, subscription.subscription_id)
