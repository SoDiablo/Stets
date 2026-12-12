"""Inventory (categories, equipment, stock movements) - API router.

Owner: Lina (Linassar). Filled by: M2-LIN-02 (categories), M2-LIN-03 (equipment), M2-LIN-04
(stock movements), M2-LIN-06 (list, search, filters).

Paths: /categories, /equipment, /stock-movements (api-contracts §4). This module serves several
resources, so the router has no common prefix: write the full path on each endpoint.
Registered in app/main.py - do not edit main.py; add endpoints only in this file.
Every endpoint declares require_roles(...) or current_user (system-architecture §5).
No DELETE endpoints (FR-06, BR-15, team policy P-04).
"""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import RoleName, User
from app.core.rbac import require_roles
from app.modules.inventory import service
from app.modules.inventory.models import Category
from app.modules.inventory.schemas import CategoryCreate, CategoryOut, CategoryUpdate

router = APIRouter(tags=["Stok Yönetimi"])

# FR-07: the Depo Sorumlusu manages categories. Reading follows api-contracts §4 (all three roles;
# Teknik Personel needs the list for the read-only stock list filter).
category_readers = require_roles(
    RoleName.YONETICI, RoleName.DEPO_SORUMLUSU, RoleName.TEKNIK_PERSONEL
)
depo = require_roles(RoleName.DEPO_SORUMLUSU)


@router.get(
    "/categories",
    response_model=list[CategoryOut],
    summary="Kategorileri listele",
    description="Tüm ürün kategorileri, ada göre sıralı (FR-07).",
    responses={401: {}, 403: {}},
)
def list_categories(
    _user: User = Depends(category_readers), session: Session = Depends(get_db)
) -> list[Category]:
    return service.list_categories(session)


@router.post(
    "/categories",
    response_model=CategoryOut,
    status_code=status.HTTP_201_CREATED,
    summary="Kategori oluştur",
    description=(
        "Yeni ürün kategorisi ekler (FR-07). Yalnız Depo Sorumlusu. Kategori adı benzersizdir; "
        "büyük/küçük harf Türkçe kurallarla yok sayılır (ör. İp ve ip aynıdır) - aynı ad varsa "
        "409 CONFLICT."
    ),
    responses={400: {}, 401: {}, 403: {}, 409: {}},
)
def create_category(
    body: CategoryCreate, _user: User = Depends(depo), session: Session = Depends(get_db)
) -> Category:
    return service.create_category(session, body)


@router.patch(
    "/categories/{category_id}",
    response_model=CategoryOut,
    summary="Kategoriyi düzenle",
    description=(
        "Kategori adını veya açıklamasını değiştirir; yalnız gönderilen alanlar güncellenir "
        "(FR-07). Yalnız Depo Sorumlusu. Aynı ad başka kategoride varsa 409 CONFLICT. "
        "Kategoriler silinmez."
    ),
    responses={400: {}, 401: {}, 403: {}, 404: {}, 409: {}},
)
def update_category(
    category_id: int,
    body: CategoryUpdate,
    _user: User = Depends(depo),
    session: Session = Depends(get_db),
) -> Category:
    return service.update_category(session, category_id, body)
