"""QR entry/exit — service layer. Owner: Kusai (P3-K4); the entry rules are P3-H4 (Hussam).

Three ways to pass a gate, one pair of functions that decides and logs (`check_in / check_out`):

| Method     | Who scans                         | Code                                        |
|------------|-----------------------------------|---------------------------------------------|
| QR_OKUT    | the member, the printed gate code | `K-…` access_points, newest one only        |
| QR_OLUSTUR | the gate reader                   | `U.…` signed, 30 seconds (member_qr.py)     |
| ERISIM_QR  | the gate reader                   | `E-…` access_passes, time range and uses    |

This file checks the *code*; entry_rules.py checks the *member's right* to enter (P3-H4). A refusal
is a normal answer (`accepted: false`), because the gate screen shows it; every attempt of a known
member is logged.
"""

import secrets
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.core import audit, deletion
from app.core.audit import AuditAction
from app.core.errors import ConflictError, NotFoundError, ValidationFailedError
from app.core.models import RoleName, User
from app.core.phone import mask_phone
from app.core.time import format_datetime, utc_now
from app.modules.access import entry_rules, member_qr, qr_image, repository
from app.modules.access.entry_rules import AccessDecision as AccessDecision  # re-export
from app.modules.access.models import (
    AccessDirection,
    AccessLog,
    AccessPass,
    AccessPoint,
    AccessResult,
)
from app.modules.access.models import AccessMethod as AccessMethod  # re-export
from app.modules.access.schemas import (
    AreaOut,
    ExitMethod,
    InsideOut,
    MemberQrOut,
    PassCreate,
    PassOut,
    PointOut,
    ReservationOption,
    ScanResult,
    VisitOut,
)
from app.modules.facilities.facilities import service as facilities
from app.modules.notifications import service as notifications
from app.modules.reservations import service as reservations

POINT_ENTITY = "access_point"
STAFF_QR_ENTITY = "access_pass"
LOG_ENTITY = "access_log"
EXIT_BY_STAFF = "Personel çıkışı"
EXIT_BY_SYSTEM = "Otomatik çıkış"
HISTORY_WINDOW = timedelta(hours=48)
GATE_PREFIX = "K-"
STAFF_QR_PREFIX = "E-"
DIRECTION_TITLE = {AccessDirection.GIRIS: "GİRİŞ", AccessDirection.CIKIS: "ÇIKIŞ"}

QR_DISABLED = "Bu alanda QR ile giriş kullanılmıyor."
UNKNOWN_CODE = "Bu QR kodu STETS'e ait değil."
ENTRY_NOTICE = "Bu girişi siz yapmadıysanız tesis görevlisine haber verin ve parolanızı değiştirin."
NOT_A_GATE_CODE = "Bu bir kapı kodu değil. Kapıda asılı QR kodunu okutun."
GATE_CODE_AT_READER = "Bu bir kapı kodu. Üyenin QR'ını kameraya gösterin."
OLD_GATE_CODE = "Bu kapı kodu artık geçerli değil. Görevliye haber verin."
QR_EXPIRED = "QR kodunun süresi doldu. Ekrandaki yeni kodu gösterin."
QR_SESSION_ENDED = "Bu QR kodunun oturumu sona ermiş. Tekrar giriş yapıp yeni QR oluşturun."
MEMBER_INACTIVE = "Üye hesabı pasif."
STAFF_QR_NOT_YET = "Erişim QR'ı henüz geçerli değil."
STAFF_QR_EXPIRED = "Erişim QR'ının süresi doldu."
STAFF_QR_USED_UP = "Erişim QR'ının kullanım hakkı bitti."
STAFF_QR_INACTIVE = "Erişim QR'ı iptal edilmiş."
STAFF_QR_OTHER_RESERVATION = "Erişim QR'ının randevusu bu alan için geçerli değil."
MEMBER_NOT_FOUND = "Üye bulunamadı."
NOT_INSIDE = "Üye şu an içeride görünmüyor."
RESERVATION_NOT_FOUND = "Üyenin bu randevusu bulunamadı veya artık geçerli değil."


deletion.register(
    deletion.Kind.GATE,
    deletion.Rule(
        AccessPoint,
        POINT_ENTITY,
        name="direction",
        creation=frozenset({AuditAction.ACCESS_POINT_CREATED}),
        hidden=frozenset({"code"}),
    ),
)


# --- The shared entry/exit functions ------------------------------------------------------------


def check_in(
    session: Session,
    member_user_id: int,
    facility_id: int,
    method: AccessMethod,
    *,
    point_id: int | None = None,
    pass_id: int | None = None,
    reader_user_id: int | None = None,
) -> AccessDecision:
    """Decide and log one entry attempt inside the caller's transaction (no commit)."""
    repository.get_user(session, member_user_id, for_update=True)
    decision = entry_rules.entry_decision(session, member_user_id, facility_id)
    log = _log(
        session,
        decision,
        AccessDirection.GIRIS,
        member_user_id,
        facility_id,
        method,
        point_id=point_id,
        pass_id=pass_id,
        reader_user_id=reader_user_id,
    )
    if decision.accepted:
        # The owner of the account sees at once when somebody else entered with it.
        area = facilities.get_facility(session, facility_id).name
        notifications.notify_user(
            session,
            member_user_id,
            f"Giriş yapıldı: {area} – {format_datetime(utc_now())[-5:]}",
            ENTRY_NOTICE,
            entity_type=LOG_ENTITY,
            entity_id=log.log_id,
        )
    return decision


def check_out(
    session: Session,
    member_user_id: int,
    facility_id: int,
    method: AccessMethod,
    *,
    point_id: int | None = None,
    pass_id: int | None = None,
    reader_user_id: int | None = None,
) -> AccessDecision:
    """Decide and log one exit attempt inside the caller's transaction (no commit)."""
    repository.get_user(session, member_user_id, for_update=True)
    decision = entry_rules.exit_decision(session, member_user_id, facility_id)
    _log(
        session,
        decision,
        AccessDirection.CIKIS,
        member_user_id,
        facility_id,
        method,
        point_id=point_id,
        pass_id=pass_id,
        reader_user_id=reader_user_id,
    )
    return decision


def _log(
    session: Session,
    decision: AccessDecision,
    direction: AccessDirection,
    member_user_id: int,
    facility_id: int,
    method: AccessMethod,
    **source: int | None,
) -> AccessLog:
    return repository.add(
        session,
        AccessLog(
            member_user_id=member_user_id,
            facility_id=facility_id,
            direction=direction,
            method=method,
            result=AccessResult.KABUL if decision.accepted else AccessResult.RED,
            refusal_reason=decision.reason,
            reservation_id=decision.reservation_id,
            subscription_id=decision.subscription_id,
            created_at=utc_now(),
            **source,
        ),
    )


# --- Exits without a scan (P3-H4) ---------------------------------------------------------------


def list_for_user(session: Session, member_user_id: int) -> list[AccessLog]:
    """#178: every entry and exit attempt of one member, newest first."""
    return repository.logs_of(session, member_user_id)


def my_history(session: Session, member: User) -> list[VisitOut]:
    """The member's own visits with an entry or exit in the last 48 hours, newest first."""
    since = utc_now() - HISTORY_WINDOW
    logs = repository.accepted_since(session, member.user_id, since)
    closed = repository.closed_by(session, [log.log_id for log in logs], LOG_ENTITY)
    visits: list[VisitOut] = []
    for log in logs:
        if log.direction == AccessDirection.GIRIS:
            visits.append(
                VisitOut(
                    visit_id=log.log_id,
                    facility_name=facilities.get_facility(session, log.facility_id).name,
                    entered_at=log.created_at,
                    entry_method=log.method,
                    exited_at=None,
                    exit_method=None,
                )
            )
        elif visits and visits[-1].exited_at is None:
            visits[-1].exited_at = log.created_at
            visits[-1].exit_method = ExitMethod(log.method)
            if log.log_id in closed:  # an exit without a scan keeps the method of its entry
                by_staff = closed[log.log_id] is not None
                visits[-1].exit_method = ExitMethod.PERSONEL if by_staff else ExitMethod.OTOMATIK
    return visits[::-1]


def pass_ids_of(session: Session, member_user_id: int) -> list[int]:
    return repository.pass_ids_of(session, member_user_id)


def list_inside(session: Session) -> list[InsideOut]:
    return [
        InsideOut(
            user_id=entry.member_user_id,
            full_name=session.get(User, entry.member_user_id).full_name,
            facility_name=facilities.get_facility(session, entry.facility_id).name,
            entered_at=entry.created_at,
        )
        for entry in repository.open_entries(session)
    ]


def staff_exit(session: Session, actor: User, member_user_id: int) -> None:
    """Close the open entry of a member who left without scanning."""
    _member_or_404(session, member_user_id)
    if not _close_entry(session, member_user_id, EXIT_BY_STAFF, actor.user_id):
        raise ConflictError(NOT_INSIDE)
    session.commit()


def close_entries_before(session: Session, before: datetime) -> int:
    """System exit for every entry made before `before` and still open; how many. No commit."""
    return sum(
        _close_entry(session, entry.member_user_id, EXIT_BY_SYSTEM, None, before)
        for entry in repository.open_entries(session, before)
    )


def _close_entry(
    session: Session,
    member_user_id: int,
    reason: str,
    user_id: int | None,
    before: datetime | None = None,
) -> bool:
    member = repository.get_user(session, member_user_id, for_update=True)
    entry = entry_rules.inside_log(session, member_user_id)  # read again under the lock
    if entry is None or (before is not None and entry.created_at >= before):
        return False
    exit_log = repository.add(
        session,
        AccessLog(
            member_user_id=member_user_id,
            facility_id=entry.facility_id,
            direction=AccessDirection.CIKIS,
            # The column knows only the QR methods, so the entry's is kept; the audit log tells
            # who closed it and why.
            method=entry.method,
            result=AccessResult.KABUL,
            reader_user_id=user_id,
            created_at=utc_now(),
        ),
    )
    audit.log(
        session,
        user_id,
        AuditAction.ACCESS_ENTRY_CLOSED,
        LOG_ENTITY,
        exit_log.log_id,
        {"member": member.full_name, "facility_id": entry.facility_id, "reason": reason},
    )
    return True


# --- Gate codes (Yönetici / Teknik Personel) ----------------------------------------------------


def _qr_area(session: Session, facility_id: int, *, for_update: bool = False):
    facility = facilities.get_facility(session, facility_id, for_update=for_update)
    if not facility.qr_enabled:
        raise ConflictError(QR_DISABLED)
    return facility


def list_areas(session: Session) -> list[AreaOut]:
    areas = facilities.list_qr_areas(session)
    points = {
        (point.facility_id, point.direction): PointOut.model_validate(point)
        for point in repository.active_points(session, [area.facility_id for area in areas])
    }
    return [
        AreaOut(
            facility_id=area.facility_id,
            name=area.name,
            entry=points.get((area.facility_id, AccessDirection.GIRIS)),
            exit=points.get((area.facility_id, AccessDirection.CIKIS)),
        )
        for area in areas
    ]


def create_point(
    session: Session, actor: User, facility_id: int, direction: AccessDirection
) -> PointOut:
    """A new gate code; the previous one of the same gate stops working at once."""
    facility = _qr_area(session, facility_id, for_update=True)
    repository.deactivate_points(session, facility_id, direction)
    point = repository.add(
        session,
        AccessPoint(
            facility_id=facility_id,
            direction=direction,
            code=GATE_PREFIX + secrets.token_hex(16),
            is_active=True,
            created_by=actor.user_id,
            created_at=utc_now(),
        ),
    )
    audit.log(
        session,
        actor.user_id,
        AuditAction.ACCESS_POINT_CREATED,
        POINT_ENTITY,
        point.point_id,
        {"facility_id": facility.facility_id, "direction": direction},
    )
    session.commit()
    return PointOut.model_validate(point)


def points_pdf(session: Session, facility_id: int) -> bytes:
    facility = _qr_area(session, facility_id)
    points = {point.direction: point for point in repository.active_points(session, [facility_id])}
    if not points:
        raise ConflictError("Önce bu alan için kapı kodu oluşturun.")
    pages = [
        qr_image.PrintPage(
            heading=facility.name,
            title=title,
            code=points[direction].code,
            lines=[
                "STETS üye panelinde “QR Okut” sayfasını açın ve bu kodu okutun.",
                f"Oluşturulma: {format_datetime(points[direction].created_at)}",
            ],
        )
        for direction, title in DIRECTION_TITLE.items()
        if direction in points
    ]
    return qr_image.to_pdf(f"{facility.name} kapı kodları", pages)


# --- QR Okut: the member scans the gate ---------------------------------------------------------


def scan_gate(session: Session, member: User, code: str) -> ScanResult:
    point = repository.point_by_code(session, code) if code.startswith(GATE_PREFIX) else None
    if point is None:
        return _result(AccessDecision(False, NOT_A_GATE_CODE))
    facility = facilities.get_facility(session, point.facility_id)
    if not point.is_active or not facility.qr_enabled:
        decision = AccessDecision(False, QR_DISABLED if point.is_active else OLD_GATE_CODE)
        _log(
            session,
            decision,
            point.direction,
            member.user_id,
            point.facility_id,
            AccessMethod.QR_OKUT,
            point_id=point.point_id,
        )
    else:
        check = check_in if point.direction == AccessDirection.GIRIS else check_out
        decision = check(
            session,
            member.user_id,
            point.facility_id,
            AccessMethod.QR_OKUT,
            point_id=point.point_id,
        )
    session.commit()
    return _result(decision, point.direction, facility.name, member)


def _result(
    decision: AccessDecision,
    direction: AccessDirection | None = None,
    facility_name: str | None = None,
    member: User | None = None,
    *,
    for_staff: bool = False,
) -> ScanResult:
    return ScanResult(
        accepted=decision.accepted,
        reason=decision.reason,
        direction=direction,
        facility_name=facility_name,
        member_name=member.full_name if member else None,
        member_user_id=member.user_id if member and for_staff else None,
        member_phone=mask_phone(member.phone) if member and for_staff else None,
    )


# --- QR Oluştur: the member shows a rotating QR -------------------------------------------------


def create_member_qr(member: User) -> MemberQrOut:
    return MemberQrOut(
        svg=qr_image.to_svg(member_qr.create(member.user_id, member.session_version)),
        expires_in=member_qr.LIFETIME_SECONDS,
    )


# --- Kapı Okuyucu: the gate reads the member's code ---------------------------------------------


def scan_at_reader(
    session: Session, reader: User, facility_id: int, direction: AccessDirection, code: str
) -> ScanResult:
    facility = _qr_area(session, facility_id)
    access_pass = None
    if code.startswith(member_qr.PREFIX):
        method = AccessMethod.QR_OLUSTUR
        member, refusal = _member_of_qr(session, code)
    elif code.startswith(STAFF_QR_PREFIX):
        method = AccessMethod.ERISIM_QR
        access_pass = repository.pass_by_code_for_update(session, code)
        member, refusal = _member_of_pass(session, access_pass, facility_id, direction)
    else:
        known = code.startswith(GATE_PREFIX)
        return _result(AccessDecision(False, GATE_CODE_AT_READER if known else UNKNOWN_CODE))
    if member is None:
        return _result(AccessDecision(False, refusal), direction, facility.name)

    if refusal is None and not member.is_active:
        refusal = MEMBER_INACTIVE
    source = {
        "pass_id": access_pass.pass_id if access_pass else None,
        "reader_user_id": reader.user_id,
    }
    if refusal is not None:
        decision = AccessDecision(False, refusal)
        _log(session, decision, direction, member.user_id, facility_id, method, **source)
    else:
        check = check_in if direction == AccessDirection.GIRIS else check_out
        decision = check(session, member.user_id, facility_id, method, **source)
    if access_pass and decision.accepted:
        if direction == AccessDirection.GIRIS:
            access_pass.used_count += 1
        audit.log(
            session,
            reader.user_id,
            AuditAction.ACCESS_PASS_USED,
            STAFF_QR_ENTITY,
            access_pass.pass_id,
            {
                "facility_id": facility_id,
                "direction": direction,
                "used_count": access_pass.used_count,
            },
        )
    session.commit()
    return _result(decision, direction, facility.name, member, for_staff=True)


def _member_of_qr(session: Session, code: str) -> tuple[User | None, str | None]:
    """The member who made the code, and why it is refused (None = the code is good)."""
    content = member_qr.read(code)
    if content is None:
        return None, UNKNOWN_CODE
    member = repository.get_user(session, content.user_id)
    if member is None:
        return None, UNKNOWN_CODE
    if content.expired:
        return member, QR_EXPIRED
    if member.session_version != content.session_version:
        return member, QR_SESSION_ENDED
    return member, None


def _member_of_pass(
    session: Session,
    access_pass: AccessPass | None,
    facility_id: int,
    direction: AccessDirection,
) -> tuple[User | None, str | None]:
    """Uses, time range and reservation only limit the entry: an old code keeps nobody inside."""
    if access_pass is None:
        return None, UNKNOWN_CODE
    member = repository.get_user(session, access_pass.member_user_id)
    if not access_pass.is_active:
        return member, STAFF_QR_INACTIVE
    if direction == AccessDirection.CIKIS:
        return member, None
    if access_pass.used_count >= access_pass.max_uses:
        return member, STAFF_QR_USED_UP
    now = utc_now()
    if now < access_pass.valid_from:
        return member, STAFF_QR_NOT_YET
    if now >= access_pass.valid_until:
        return member, STAFF_QR_EXPIRED
    if access_pass.reservation_id is not None:
        booked = _open_reservations(session, access_pass.member_user_id)
        reservation = booked.get(access_pass.reservation_id)
        if reservation is None or reservation.facility_id != facility_id:
            return member, STAFF_QR_OTHER_RESERVATION
    return member, None


# --- Staff access QR ----------------------------------------------------------------------------


def _member_or_404(session: Session, user_id: int) -> User:
    member = repository.get_user(session, user_id)
    if member is None or member.role.role_name != RoleName.UYE:
        raise NotFoundError(MEMBER_NOT_FOUND)
    return member


def _open_reservations(
    session: Session, member_user_id: int
) -> dict[int, reservations.ReservationSummary]:
    """The member's AKTIF reservations that have not ended, by id."""
    now = utc_now()
    return {
        item.reservation_id: item
        for item in reservations.list_for_user(session, member_user_id)
        if item.status == reservations.ReservationStatus.AKTIF and item.ends_at > now
    }


def list_member_reservations(session: Session, member_user_id: int) -> list[ReservationOption]:
    """What an access QR can be bound to: open reservations in QR-enabled areas."""
    _member_or_404(session, member_user_id)
    qr_areas = {area.facility_id for area in facilities.list_qr_areas(session)}
    return [
        ReservationOption.model_validate(item)
        for item in _open_reservations(session, member_user_id).values()
        if item.facility_id in qr_areas
    ]


def create_pass(session: Session, actor: User, data: PassCreate) -> PassOut:
    member = _member_or_404(session, data.member_user_id)
    if not member.is_active:
        raise ConflictError(MEMBER_INACTIVE)
    if data.reservation_id is not None:
        reservation = _open_reservations(session, member.user_id).get(data.reservation_id)
        if reservation is None:
            raise NotFoundError(RESERVATION_NOT_FOUND)
        _qr_area(session, reservation.facility_id)
        valid_from = reservation.starts_at - entry_rules.EARLY_ENTRY
        valid_until = reservation.ends_at
    else:
        valid_from, valid_until = data.valid_from, data.valid_until
        if valid_until <= utc_now():
            raise ValidationFailedError({"valid_until": "Bitiş zamanı geçmişte olamaz."})
    access_pass = repository.add(
        session,
        AccessPass(
            member_user_id=member.user_id,
            reservation_id=data.reservation_id,
            code=STAFF_QR_PREFIX + secrets.token_hex(16),
            valid_from=valid_from,
            valid_until=valid_until,
            max_uses=data.max_uses,
            used_count=0,
            is_active=True,
            created_by=actor.user_id,
            created_at=utc_now(),
        ),
    )
    audit.log(
        session,
        actor.user_id,
        AuditAction.ACCESS_PASS_CREATED,
        STAFF_QR_ENTITY,
        access_pass.pass_id,
        {
            "member": member.full_name,
            "reservation_id": data.reservation_id,
            "valid_from": valid_from.isoformat() + "Z",
            "valid_until": valid_until.isoformat() + "Z",
            "max_uses": data.max_uses,
        },
    )
    session.commit()
    return PassOut(
        pass_id=access_pass.pass_id,
        member_name=member.full_name,
        valid_from=valid_from,
        valid_until=valid_until,
        max_uses=data.max_uses,
        svg=qr_image.to_svg(access_pass.code),
    )


def pass_pdf(session: Session, pass_id: int) -> bytes:
    access_pass = repository.get_pass(session, pass_id)
    if access_pass is None:
        raise NotFoundError("Erişim QR'ı bulunamadı.")
    member = _member_or_404(session, access_pass.member_user_id)
    page = qr_image.PrintPage(
        heading=member.full_name,
        title="ERİŞİM QR'I",
        code=access_pass.code,
        lines=[
            f"Geçerlilik: {format_datetime(access_pass.valid_from)} – "
            f"{format_datetime(access_pass.valid_until)}",
            f"Kullanım hakkı: {access_pass.max_uses} giriş (çıkış sayılmaz).",
            "Kapıdaki kameraya gösterin.",
        ],
    )
    return qr_image.to_pdf("Erişim QR'ı", [page])
