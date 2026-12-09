"""/roles and /users endpoints (api-contracts §3). Owner: Kusai — M2-KUS-01.

Yönetici only (FR-04, BR-17; system-architecture §5). No DELETE: users are made passive (BR-16).
"""

from typing import Any

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import Role, RoleName, User
from app.core.pagination import Page, PageParams, page_params
from app.core.rbac import require_roles
from app.modules.users import service
from app.modules.users.schemas import (
    RoleOut,
    UserCreate,
    UserOut,
    UserStatusUpdate,
    UserUpdate,
)

router = APIRouter(tags=["Kullanıcı Yönetimi"])

yonetici = require_roles(RoleName.YONETICI)


@router.get(
    "/roles",
    response_model=list[RoleOut],
    summary="Rolleri listele",
    description="Sistemdeki üç rol: Yönetici, Depo Sorumlusu, Teknik Personel (FR-04).",
    responses={401: {}, 403: {}},
)
def list_roles(_user: User = Depends(yonetici), session: Session = Depends(get_db)) -> list[Role]:
    return service.list_roles(session)


@router.get(
    "/users",
    response_model=Page[UserOut],
    summary="Kullanıcıları listele",
    description=(
        "Ad soyad veya e-postada arama (`q`), role ve duruma göre filtre; sayfalı liste (FR-04). "
        "Sıralama: `full_name`, `email`, `created_at` (azalan için başına `-`)."
    ),
    responses={400: {}, 401: {}, 403: {}},
)
def list_users(
    q: str | None = Query(None, max_length=100, description="Ad soyad veya e-posta içinde ara."),
    role: RoleName | None = Query(None, description="Rol kodu."),
    is_active: bool | None = Query(None, description="true: aktif, false: pasif."),
    sort: str | None = Query(None, description="Sıralama alanı, ör. `full_name`, `-created_at`."),
    page: PageParams = Depends(page_params),
    _user: User = Depends(yonetici),
    session: Session = Depends(get_db),
) -> Page[Any]:
    return service.list_users(session, page, q=q, role=role, is_active=is_active, sort=sort)


@router.post(
    "/users",
    response_model=UserOut,
    status_code=status.HTTP_201_CREATED,
    summary="Kullanıcı oluştur",
    description=(
        "Ad soyad, e-posta, rol ve ilk parola ile yeni kullanıcı (FR-04). "
        "Parola en az 8 karakter (P-01). Aynı e-posta varsa 409 CONFLICT."
    ),
    responses={400: {}, 401: {}, 403: {}, 409: {}},
)
def create_user(
    body: UserCreate, user: User = Depends(yonetici), session: Session = Depends(get_db)
) -> User:
    return service.create_user(session, user, body)


@router.patch(
    "/users/{user_id}",
    response_model=UserOut,
    summary="Kullanıcıyı düzenle",
    description=(
        "Ad soyad, e-posta veya rol değiştirilir; yalnız gönderilen alanlar güncellenir (FR-04). "
        "Yönetici kendi rolünü değiştiremez (409, BR-17)."
    ),
    responses={400: {}, 401: {}, 403: {}, 404: {}, 409: {}},
)
def update_user(
    user_id: int,
    body: UserUpdate,
    user: User = Depends(yonetici),
    session: Session = Depends(get_db),
) -> User:
    return service.update_user(session, user, user_id, body)


@router.patch(
    "/users/{user_id}/status",
    response_model=UserOut,
    summary="Kullanıcıyı aktifleştir veya pasife al",
    description=(
        "Kullanıcılar silinmez, pasife alınır (BR-16). Pasif kullanıcı giriş yapamaz; açık oturumu "
        "bir sonraki istekte sona erer. Yönetici kendi hesabını pasife alamaz (409, BR-16)."
    ),
    responses={400: {}, 401: {}, 403: {}, 404: {}, 409: {}},
)
def set_user_status(
    user_id: int,
    body: UserStatusUpdate,
    user: User = Depends(yonetici),
    session: Session = Depends(get_db),
) -> User:
    return service.set_user_status(session, user, user_id, body.is_active)
