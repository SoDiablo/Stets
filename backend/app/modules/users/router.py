"""/roles, /users and /members endpoints. Owner: Kusai — M2-KUS-01, P3-K1.

/roles and /users: Yönetici only (FR-04, BR-17). /members: Yönetici and Teknik Personel;
/members/register is public (self-registration). Used accounts are made passive (BR-16).
"""

from typing import Any

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import Role, RoleName, User
from app.core.pagination import Page, PageParams, page_params
from app.core.rbac import require_roles
from app.modules.assignments import service as assignments
from app.modules.users import service
from app.modules.users.schemas import (
    LinkablePersonOut,
    MemberCreate,
    MemberOut,
    MemberRegister,
    MemberUpdate,
    RoleOut,
    UserCreate,
    UserOut,
    UserStatusUpdate,
    UserUpdate,
)

router = APIRouter(tags=["Kullanıcı Yönetimi"])

yonetici = require_roles(RoleName.YONETICI)
member_staff = require_roles(RoleName.YONETICI, RoleName.TEKNIK_PERSONEL)


@router.get(
    "/roles",
    response_model=list[RoleOut],
    summary="Rolleri listele",
    description="Personel rolleri: Yönetici, Depo Sorumlusu, Teknik Personel (FR-04).",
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
    q: str | None = Query(None, max_length=100, description="Ad, e-posta veya telefonda ara."),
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
        "Kullanılmış hesap silinmez, pasife alınır (BR-16). Pasif kullanıcı giriş yapamaz; "
        "açık oturumu bir sonraki istekte sona erer. "
        "Yönetici kendi hesabını pasife alamaz (409, BR-16)."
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


# --- Members (P3-K1) ---------------------------------------------------------------------------


@router.post(
    "/members/register",
    response_model=MemberOut,
    status_code=status.HTTP_201_CREATED,
    summary="Üye kaydı oluştur",
    description=(
        "Oturum gerektirmez. Hesabın rolü her zaman Üye'dir ve yeni bir kişi kaydı açılır; "
        "mevcut kişilerle otomatik eşleştirme yapılmaz. Aynı e-posta varsa 409. "
        "Bir IP adresinden saatte en fazla 5 kayıt isteği kabul edilir (429)."
    ),
    responses={400: {}, 409: {}, 429: {}},
)
def register_member(body: MemberRegister, session: Session = Depends(get_db)) -> User:
    return service.register_member(session, body)


@router.get(
    "/members",
    response_model=Page[MemberOut],
    summary="Üyeleri listele",
    description="Üye hesapları; ad soyad, e-posta veya telefonda arama (`q`), sayfalı.",
    responses={401: {}, 403: {}},
)
def list_members(
    q: str | None = Query(None, max_length=100, description="Ad, e-posta veya telefonda ara."),
    is_active: bool | None = Query(None, description="true: aktif, false: pasif."),
    page: PageParams = Depends(page_params),
    _user: User = Depends(member_staff),
    session: Session = Depends(get_db),
) -> Page[Any]:
    return service.list_users(session, page, q=q, role=RoleName.UYE, is_active=is_active)


@router.post(
    "/members",
    response_model=MemberOut,
    status_code=status.HTTP_201_CREATED,
    summary="Üye hesabı oluştur",
    description=(
        "Yönetici veya Teknik Personel üye adına hesap açar. `person_id` verilirse hesap mevcut "
        "kişiye bağlanır, verilmezse yeni kişi kaydı açılır. Kişi başka hesaba bağlıysa 409."
    ),
    responses={400: {}, 401: {}, 403: {}, 404: {}, 409: {}},
)
def create_member(
    body: MemberCreate, user: User = Depends(member_staff), session: Session = Depends(get_db)
) -> User:
    return service.create_member(session, user, body)


@router.patch(
    "/members/{user_id}",
    response_model=MemberOut,
    summary="Üyenin adını ve telefonunu düzenle",
    description=(
        "Yönetici veya Teknik Personel. Bağlı kişi kaydı aynı işlemde güncellenir. "
        "Üye olmayan hesap 404."
    ),
    responses={400: {}, 401: {}, 403: {}, 404: {}},
)
def update_member(
    user_id: int,
    body: MemberUpdate,
    user: User = Depends(member_staff),
    session: Session = Depends(get_db),
) -> User:
    return service.update_member(session, user, user_id, body)


@router.get(
    "/members/linkable-persons",
    response_model=list[LinkablePersonOut],
    summary="Hesaba bağlanabilecek kişileri ara",
    description="Üye hesabı olmayan aktif kişiler; ada göre en fazla 20 sonuç.",
    responses={400: {}, 401: {}, 403: {}},
)
def linkable_persons(
    q: str = Query(min_length=2, max_length=120, description="Ad soyad içinde ara."),
    _user: User = Depends(member_staff),
    session: Session = Depends(get_db),
) -> list[Any]:
    return assignments.linkable_persons(session, q)
