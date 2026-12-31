"""/auth endpoints: login, logout, password change, me (api-contracts §3). Owner: Kusai."""

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import User
from app.core.security import (
    clear_session_cookie,
    create_session_token,
    current_user,
    set_session_cookie,
)
from app.modules.auth import service
from app.modules.auth.schemas import LoginRequest, MeOut, PasswordChangeRequest, UserOut

router = APIRouter(prefix="/auth", tags=["Kimlik Doğrulama"])


@router.post(
    "/login",
    response_model=UserOut,
    summary="Giriş yap",
    description=(
        "E-posta ve parola ile giriş (FR-01). Başarılı girişte `stets_session` çerezi verilir. "
        "3 hatalı denemeden sonra hesap 15 dakika kilitlenir (FR-02, 423)."
    ),
    responses={401: {}, 403: {}, 423: {}},
)
def login(body: LoginRequest, response: Response, session: Session = Depends(get_db)) -> User:
    user = service.login(session, body.email, body.password)
    token = create_session_token(user.user_id, user.role.role_name, user.session_version)
    set_session_cookie(response, token)
    return user


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Çıkış yap",
    description="Oturumu sonlandırır ve çerezi siler (FR-42: çıkış kaydı tutulur).",
    responses={401: {}},
)
def logout(user: User = Depends(current_user), session: Session = Depends(get_db)) -> Response:
    service.logout(session, user)
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    clear_session_cookie(response)
    return response


@router.post(
    "/password/change",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Parola değiştir",
    description=(
        "Giriş yapmış kullanıcı kendi parolasını değiştirir (FR-05). Yeni parola en az 8 karakter "
        "olmalı, harf ve rakam içermelidir. Mevcut parola hatalıysa 400, yeni parola eskisiyle "
        "aynıysa 409. Oturum açık kalır."
    ),
    responses={400: {}, 401: {}, 409: {}},
)
def change_password(
    body: PasswordChangeRequest,
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
) -> Response:
    service.change_password(session, user, body.current_password, body.new_password)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/me",
    response_model=MeOut,
    summary="Oturumdaki kullanıcı",
    description="Giriş yapmış kullanıcının kimliği ve rolü (FR-03).",
    responses={401: {}},
)
def me(user: User = Depends(current_user)) -> User:
    return user
