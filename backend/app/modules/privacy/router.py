"""KVKK — API router (#178). Owner: Kusai.

Public: the version of the text and who is responsible. Members: only their own data.
Yönetici: settings and the erasure requests.
"""

from typing import Literal

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import RoleName, User
from app.core.pagination import Page, PageParams, page_params
from app.core.rbac import require_roles
from app.core.time import today_local
from app.modules.privacy import export, service
from app.modules.privacy.models import ErasureStatus
from app.modules.privacy.schemas import (
    ErasureApprove,
    ErasureCreate,
    ErasureReject,
    ErasureRequestOut,
    MyData,
    NoticeConfirm,
    NoticeOut,
    SettingsUpdate,
)
from app.modules.users import service as users

router = APIRouter(tags=["KVKK"])

yonetici = require_roles(RoleName.YONETICI)
member_only = require_roles(RoleName.UYE)


@router.get(
    "/privacy/notice",
    response_model=NoticeOut,
    summary="Aydınlatma Metni sürümü ve veri sorumlusu",
    description="Oturum gerektirmez; /kvkk, /gizlilik ve kayıt sayfası kullanır.",
)
def get_notice(session: Session = Depends(get_db)) -> NoticeOut:
    return service.get_notice(session)


@router.patch(
    "/privacy/settings",
    response_model=NoticeOut,
    summary="Veri sorumlusu bilgilerini düzenle",
    responses={400: {}, 401: {}, 403: {}},
)
def update_settings(
    body: SettingsUpdate, user: User = Depends(yonetici), session: Session = Depends(get_db)
) -> NoticeOut:
    return service.update_settings(session, user, body)


@router.post(
    "/me/privacy-notice",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Aydınlatma Metni'ni okudum",
    responses={400: {}, 401: {}, 403: {}},
)
def confirm_notice(
    body: NoticeConfirm, user: User = Depends(member_only), session: Session = Depends(get_db)
) -> None:
    users.confirm_privacy_notice(session, user, body.version)


@router.get(
    "/me/data",
    response_model=MyData,
    summary="Verilerim",
    responses={401: {}, 403: {}},
)
def my_data(user: User = Depends(member_only), session: Session = Depends(get_db)) -> MyData:
    return service.my_data(session, user)


@router.get(
    "/me/data/export",
    summary="Verilerimi indir",
    description="Üyenin yalnız kendi kayıtları, PDF veya JSON dosyası olarak.",
    response_class=Response,
    responses={400: {}, 401: {}, 403: {}},
)
def export_my_data(
    file_format: Literal["pdf", "json"] = Query(alias="format"),
    user: User = Depends(member_only),
    session: Session = Depends(get_db),
) -> Response:
    data = service.export_data(session, user)
    is_pdf = file_format == "pdf"
    name = f"verilerim-{today_local():%Y-%m-%d}.{file_format}"
    return Response(
        content=export.to_pdf(data) if is_pdf else export.to_json(data),
        media_type="application/pdf" if is_pdf else "application/json",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@router.post(
    "/me/erasure-requests",
    response_model=MyData,
    status_code=status.HTTP_201_CREATED,
    summary="Verilerimin silinmesini talep et",
    description="Yönetici inceler. Bekleyen bir talep varken yenisi açılamaz (409).",
    responses={400: {}, 401: {}, 403: {}, 409: {}},
)
def request_erasure(
    body: ErasureCreate, user: User = Depends(member_only), session: Session = Depends(get_db)
) -> MyData:
    return service.request_erasure(session, user, body.reason)


@router.get(
    "/privacy/erasure-requests",
    response_model=Page[ErasureRequestOut],
    summary="KVKK talepleri",
    description="Bekleyenler önce.",
    responses={400: {}, 401: {}, 403: {}},
)
def list_requests(
    status_filter: ErasureStatus | None = Query(None, alias="status"),
    page: PageParams = Depends(page_params),
    _user: User = Depends(yonetici),
    session: Session = Depends(get_db),
) -> Page[ErasureRequestOut]:
    return service.list_requests(session, page, status_filter)


@router.post(
    "/privacy/erasure-requests/{request_id}/approve",
    response_model=ErasureRequestOut,
    summary="Talebi onayla ve üyeyi anonimleştir",
    description=(
        "Ad, e-posta ve telefon silinir, hesap kapanır, açık abonelikler ve gelecek randevular "
        "sona erer; geçmiş kayıtlar anonim adla kalır. Açık zimmet varsa 409. Geri alınamaz."
    ),
    responses={400: {}, 401: {}, 403: {}, 404: {}, 409: {}},
)
def approve_request(
    request_id: int,
    body: ErasureApprove,
    user: User = Depends(yonetici),
    session: Session = Depends(get_db),
) -> ErasureRequestOut:
    return service.approve(session, user, request_id, body.reason)


@router.post(
    "/privacy/erasure-requests/{request_id}/reject",
    response_model=ErasureRequestOut,
    summary="Talebi reddet",
    description="Gerekçe zorunludur; üyeye bildirilir.",
    responses={400: {}, 401: {}, 403: {}, 404: {}, 409: {}},
)
def reject_request(
    request_id: int,
    body: ErasureReject,
    user: User = Depends(yonetici),
    session: Session = Depends(get_db),
) -> ErasureRequestOut:
    return service.reject(session, user, request_id, body.reason)
