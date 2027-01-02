"""QR entry/exit — API router (P3-K4). Owner: Kusai.

Yönetici and Teknik Personel create codes and run the gate reader; the member scans the gate or
shows a rotating QR. Depo Sorumlusu has no access (403).
"""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import RoleName, User
from app.core.rbac import require_roles
from app.core.security import do_not_extend_session
from app.modules.access import service
from app.modules.access.schemas import (
    AreaOut,
    InsideOut,
    MemberQrOut,
    PassCreate,
    PassOut,
    PointCreate,
    PointOut,
    ReaderScanRequest,
    ReservationOption,
    ScanRequest,
    ScanResult,
    VisitOut,
)

router = APIRouter(prefix="/access", tags=["QR Giriş-Çıkış"])

gate_staff = require_roles(RoleName.YONETICI, RoleName.TEKNIK_PERSONEL)
member_only = require_roles(RoleName.UYE)


def _pdf(content: bytes, name: str) -> Response:
    return Response(
        content=content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@router.get(
    "/areas",
    response_model=list[AreaOut],
    summary="QR etkin alanlar ve kapı kodları",
    responses={401: {}, 403: {}},
)
def list_areas(
    _user: User = Depends(gate_staff), session: Session = Depends(get_db)
) -> list[AreaOut]:
    return service.list_areas(session)


@router.post(
    "/areas/{facility_id}/points",
    response_model=PointOut,
    status_code=201,
    summary="Kapı kodu oluştur veya yenile",
    description="Aynı kapının eski kodu hemen geçersiz olur. QR etkin olmayan alanda 409.",
    responses={401: {}, 403: {}, 404: {}, 409: {}},
)
def create_point(
    facility_id: int,
    body: PointCreate,
    user: User = Depends(gate_staff),
    session: Session = Depends(get_db),
) -> PointOut:
    return service.create_point(session, user, facility_id, body.direction)


@router.get(
    "/areas/{facility_id}/points/pdf",
    response_class=Response,
    summary="Kapı kodlarını yazdır (PDF)",
    responses={401: {}, 403: {}, 404: {}, 409: {}},
)
def points_pdf(
    facility_id: int, _user: User = Depends(gate_staff), session: Session = Depends(get_db)
) -> Response:
    return _pdf(service.points_pdf(session, facility_id), f"kapi-kodlari-{facility_id}.pdf")


@router.post(
    "/scan",
    response_model=ScanResult,
    summary="QR Okut: kapı kodunu okut",
    description="Oturumdaki üye için giriş veya çıkış. Ret de 200 döner (`accepted: false`).",
    responses={400: {}, 401: {}, 403: {}},
)
def scan_gate(
    body: ScanRequest, user: User = Depends(member_only), session: Session = Depends(get_db)
) -> ScanResult:
    return service.scan_gate(session, user, body.code)


@router.get(
    "/my-qr",
    response_model=MemberQrOut,
    summary="QR Oluştur: üyenin dinamik QR'ı",
    description="İmzalı, 30 saniye geçerli QR. Sayfa kendiliğinden yeniler; oturumu uzatmaz.",
    responses={401: {}, 403: {}},
)
def my_qr(request: Request, user: User = Depends(member_only)) -> MemberQrOut:
    do_not_extend_session(request)
    return service.create_member_qr(user)


@router.get(
    "/my-history",
    response_model=list[VisitOut],
    summary="Giriş geçmişim",
    description="Üyenin yalnızca kendi giriş ve çıkışları, son 48 saat, en yeni önce.",
    responses={401: {}, 403: {}},
)
def my_history(
    user: User = Depends(member_only), session: Session = Depends(get_db)
) -> list[VisitOut]:
    return service.my_history(session, user)


@router.post(
    "/reader/scan",
    response_model=ScanResult,
    summary="Kapı Okuyucu: üyenin QR'ını oku",
    description=(
        "Dinamik üye QR'ı veya erişim QR'ı. Ret de 200 döner (`accepted: false` ve neden)."
    ),
    responses={400: {}, 401: {}, 403: {}, 404: {}, 409: {}},
)
def scan_at_reader(
    body: ReaderScanRequest, user: User = Depends(gate_staff), session: Session = Depends(get_db)
) -> ScanResult:
    return service.scan_at_reader(session, user, body.facility_id, body.direction, body.code)


@router.get(
    "/members/{user_id}/reservations",
    response_model=list[ReservationOption],
    summary="Erişim QR'ı için üyenin açık randevuları",
    responses={401: {}, 403: {}, 404: {}},
)
def list_member_reservations(
    user_id: int, _user: User = Depends(gate_staff), session: Session = Depends(get_db)
) -> list[ReservationOption]:
    return service.list_member_reservations(session, user_id)


@router.get(
    "/inside",
    response_model=list[InsideOut],
    summary="Şu an içeride olan üyeler",
    responses={401: {}, 403: {}},
)
def list_inside(
    _user: User = Depends(gate_staff), session: Session = Depends(get_db)
) -> list[InsideOut]:
    return service.list_inside(session)


@router.post(
    "/members/{user_id}/exit",
    status_code=204,
    summary="Üyenin çıkışını yap",
    description="Çıkış okutmayı unutan üyenin açık girişini kapatır. İçeride değilse 409.",
    responses={401: {}, 403: {}, 404: {}, 409: {}},
)
def staff_exit(
    user_id: int, user: User = Depends(gate_staff), session: Session = Depends(get_db)
) -> None:
    service.staff_exit(session, user, user_id)


@router.post(
    "/passes",
    response_model=PassOut,
    status_code=201,
    summary="Üye için erişim QR'ı oluştur",
    description="Bir randevuya veya en fazla 24 saatlik aralığa bağlıdır; en çok 10 giriş.",
    responses={400: {}, 401: {}, 403: {}, 404: {}, 409: {}},
)
def create_pass(
    body: PassCreate, user: User = Depends(gate_staff), session: Session = Depends(get_db)
) -> PassOut:
    return service.create_pass(session, user, body)


@router.get(
    "/passes/{pass_id}/pdf",
    response_class=Response,
    summary="Erişim QR'ını yazdır (PDF)",
    responses={401: {}, 403: {}, 404: {}},
)
def pass_pdf(
    pass_id: int, _user: User = Depends(gate_staff), session: Session = Depends(get_db)
) -> Response:
    return _pdf(service.pass_pdf(session, pass_id), f"erisim-qr-{pass_id}.pdf")
