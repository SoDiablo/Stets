"""KVKK (#178): notice, the member's own data, erasure requests. Owner: Kusai.

An approved request makes the member anonymous, it deletes nothing: the name becomes
"Silinmiş Üye #id", e-mail and phone are emptied, the login stops, active subscriptions close and
future reservations are released through their own services. Past reservations, payments, entries
and audit entries stay with the anonymous name.
"""

from typing import Any

from sqlalchemy.orm import Session

from app.core import audit
from app.core.audit import AuditAction
from app.core.errors import ConflictError, NotFoundError
from app.core.models import User
from app.core.pagination import Page, PageParams, paginate
from app.core.privacy import NOTICE_VERSION
from app.core.time import utc_now
from app.modules.access import service as access
from app.modules.assignments import service as assignments
from app.modules.facilities.facilities import service as facilities
from app.modules.notifications import service as notifications
from app.modules.privacy import repository
from app.modules.privacy.models import ErasureRequest, ErasureStatus, PrivacySettings
from app.modules.privacy.schemas import (
    ErasureRequestOut,
    MyData,
    MyErasureRequest,
    NoticeOut,
    SettingsUpdate,
)
from app.modules.reservations import service as reservations
from app.modules.subscriptions import service as subscriptions
from app.modules.subscriptions.management import service as subscription_management
from app.modules.users import service as users

REQUEST_ENTITY = "erasure_request"
SETTINGS_ENTITY = "privacy_settings"
DEFAULT_CONTROLLER = {
    "controller_name": "STETS Spor Tesisi (örnek)",
    "controller_address": "Örnek Mahallesi, Spor Caddesi No: 1, Kocaeli",
    "controller_email": "kvkk@stets.local",
}
CLOSE_REASON = "KVKK silme talebi onaylandı."

REQUEST_NOT_FOUND = "KVKK talebi bulunamadı."
ALREADY_WAITING = "Bekleyen bir silme talebiniz zaten var."
ALREADY_DECIDED = "Bu talep daha önce sonuçlandırılmış."
OPEN_ASSIGNMENT = "Üyenin açık zimmeti var. Önce zimmet iade edilmeli."


# --- Notice ------------------------------------------------------------------------------------


def get_notice(session: Session) -> NoticeOut:
    saved = repository.get_settings(session)
    values = (
        DEFAULT_CONTROLLER
        if saved is None
        else {name: getattr(saved, name) for name in DEFAULT_CONTROLLER}
    )
    return NoticeOut(version=NOTICE_VERSION, **values)


def update_settings(session: Session, actor: User, data: SettingsUpdate) -> NoticeOut:
    old = get_notice(session)
    values = data.model_dump()
    row = repository.get_settings(session, for_update=True)
    if row is None:
        row = PrivacySettings(settings_id=repository.SETTINGS_ID)
    for name, value in values.items():
        setattr(row, name, value)
    row.updated_by, row.updated_at = actor.user_id, utc_now()
    repository.add(session, row)
    changes = {
        name: {"old": getattr(old, name), "new": value}
        for name, value in values.items()
        if getattr(old, name) != value
    }
    if changes:
        audit.log(
            session,
            actor.user_id,
            AuditAction.PRIVACY_SETTINGS_CHANGED,
            SETTINGS_ENTITY,
            repository.SETTINGS_ID,
            changes,
        )
    session.commit()
    return get_notice(session)


# --- The member's own data ---------------------------------------------------------------------


def _open_assignments(session: Session, member: User) -> int:
    if member.person_id is None:
        return 0
    return assignments.open_assignment_count(session, member.person_id)


def my_data(session: Session, member: User) -> MyData:
    request = repository.latest_request(session, member.user_id)
    return MyData(
        full_name=member.full_name,
        email=member.email,
        phone=member.phone,
        created_at=member.created_at,
        privacy_notice_version=member.privacy_notice_version,
        privacy_notice_at=member.privacy_notice_at,
        open_assignments=_open_assignments(session, member),
        erasure_request=None if request is None else MyErasureRequest.model_validate(request),
    )


def request_erasure(session: Session, member: User, reason: str | None) -> MyData:
    member = users.lock_member(session, member.user_id)  # one request at a time
    latest = repository.latest_request(session, member.user_id)
    if latest is not None and latest.status == ErasureStatus.BEKLIYOR:
        raise ConflictError(ALREADY_WAITING)
    request = repository.add(
        session,
        ErasureRequest(
            member_user_id=member.user_id,
            reason=(reason or "").strip() or None,
            status=ErasureStatus.BEKLIYOR,
            created_at=utc_now(),
        ),
    )
    audit.log(
        session,
        member.user_id,
        AuditAction.ERASURE_REQUESTED,
        REQUEST_ENTITY,
        request.request_id,
        {"member": member.full_name},
    )
    for user_id in users.active_yonetici_ids(session):
        notifications.notify_user(
            session,
            user_id,
            "Yeni KVKK talebi",
            "Bir üye verilerinin silinmesini istedi. KVKK Talepleri sayfasından inceleyin.",
            entity_type=REQUEST_ENTITY,
            entity_id=request.request_id,
        )
    session.commit()
    return my_data(session, member)


# --- Erasure requests (Yönetici) ---------------------------------------------------------------


def list_requests(
    session: Session, params: PageParams, status: ErasureStatus | None
) -> Page[ErasureRequestOut]:
    page = paginate(session, repository.requests_query(status), params)
    return Page(
        items=_requests_out(session, page.items),
        total=page.total,
        page=page.page,
        page_size=page.page_size,
    )


def _requests_out(session: Session, rows: list[ErasureRequest]) -> list[ErasureRequestOut]:
    ids = {row.member_user_id for row in rows} | {row.decided_by for row in rows if row.decided_by}
    people = users.users_by_id(session, ids)
    return [
        ErasureRequestOut(
            **MyErasureRequest.model_validate(row).model_dump(),
            request_id=row.request_id,
            member_user_id=row.member_user_id,
            member_name=people[row.member_user_id].full_name,
            decided_by_name=people[row.decided_by].full_name if row.decided_by else None,
            open_assignments=_open_assignments(session, people[row.member_user_id]),
        )
        for row in rows
    ]


def _locked_request(session: Session, request_id: int) -> tuple[ErasureRequest, User]:
    """The member's account first (LOCKING CONTRACT in subscriptions/jobs.py), then the request."""
    found = repository.get_request(session, request_id)
    if found is None:
        raise NotFoundError(REQUEST_NOT_FOUND)
    member = users.lock_member(session, found.member_user_id)
    request = repository.get_request(session, request_id, for_update=True)
    if request.status != ErasureStatus.BEKLIYOR:
        raise ConflictError(ALREADY_DECIDED)
    return request, member


def _decide(
    session: Session,
    actor: User,
    request: ErasureRequest,
    status: ErasureStatus,
    reason: str | None,
) -> None:
    request.status = status
    request.decided_by, request.decided_at = actor.user_id, utc_now()
    request.decision_reason = (reason or "").strip() or None
    session.flush()


def reject(session: Session, actor: User, request_id: int, reason: str) -> ErasureRequestOut:
    request, member = _locked_request(session, request_id)
    _decide(session, actor, request, ErasureStatus.REDDEDILDI, reason)
    audit.log(
        session,
        actor.user_id,
        AuditAction.ERASURE_REJECTED,
        REQUEST_ENTITY,
        request.request_id,
        {"member": member.full_name, "reason": reason},
    )
    notifications.notify_user(
        session,
        member.user_id,
        "KVKK talebiniz sonuçlandı",
        f"Silme talebiniz reddedildi: {reason}"[: notifications.MESSAGE_MAX_LENGTH],
    )
    session.commit()
    return _requests_out(session, [request])[0]


def approve(
    session: Session, actor: User, request_id: int, reason: str | None
) -> ErasureRequestOut:
    """Anonymize the member. Everything below is one transaction."""
    request, member = _locked_request(session, request_id)
    subscription_management.close_all(session, actor, member.user_id, CLOSE_REASON)
    booked = reservations.list_for_user(session, member.user_id)
    reservation_ids = [item.reservation_id for item in booked]
    reservations.release_reservations(session, reservation_ids=reservation_ids, reason=CLOSE_REASON)
    # After the release: equipment of a future reservation is back in stock by now.
    if _open_assignments(session, member):
        session.rollback()
        raise ConflictError(OPEN_ASSIGNMENT)
    notifications.notify_user(
        session,
        member.user_id,
        "Verileriniz anonimleştirildi",
        "Silme talebiniz onaylandı. Hesabınız kapatıldı ve kişisel bilgileriniz silindi.",
    )
    _decide(session, actor, request, ErasureStatus.ONAYLANDI, reason)

    old_name, old_email = member.full_name, member.email
    name, assignment_ids = users.anonymize_member(session, member)
    notifications.replace_name(session, reservation_ids, old_name, name)
    scrubbed = audit.anonymize(
        session,
        {
            "user": [member.user_id],
            "person": [] if member.person_id is None else [member.person_id],
            "subscription": [
                item.subscription_id
                for item in subscriptions.list_for_user(session, member.user_id)
            ],
            "reservation": reservation_ids,
            "assignment": assignment_ids,
            access.STAFF_QR_ENTITY: access.pass_ids_of(session, member.user_id),
            access.LOG_ENTITY: [
                row.log_id for row in access.list_for_user(session, member.user_id)
            ],
            REQUEST_ENTITY: [
                row.request_id for row in repository.requests_of(session, member.user_id)
            ],
        },
        email=old_email,
        name=name,
    )
    audit.log(
        session,
        actor.user_id,
        AuditAction.USER_ANONYMIZED,
        users.ENTITY,
        member.user_id,
        {
            "request_id": request.request_id,
            "reason": request.decision_reason,
            "anonymized_audit_rows": scrubbed,
        },
    )
    session.commit()
    return _requests_out(session, [request])[0]


# --- Download ----------------------------------------------------------------------------------


def export_data(session: Session, member: User) -> dict[str, Any]:
    """Everything the system keeps about this member, without staff names and staff notes."""
    own = subscriptions.list_for_user(session, member.user_id)
    money = subscriptions.get_member_money(session, [item.subscription_id for item in own])
    history = (
        {"assignments": []}
        if member.person_id is None
        else assignments.get_person_assignments(session, member.person_id)
    )
    booked = reservations.list_for_user(session, member.user_id)
    entries = access.list_for_user(session, member.user_id)
    photo = users.get_photo(session, member.user_id)
    areas = {
        facility_id: facilities.get_facility(session, facility_id).name
        for facility_id in {row.facility_id for row in entries}
    }
    return {
        "profile": {
            "user_id": member.user_id,
            "full_name": member.full_name,
            "email": member.email,
            "phone": member.phone,
            "photo": photo and photo.image,
            "photo_consent_at": photo and photo.consent_at,
            "created_at": member.created_at,
            "privacy_notice_version": member.privacy_notice_version,
            "privacy_notice_at": member.privacy_notice_at,
        },
        "reservations": [
            {
                "facility": item.facility_name,
                "starts_at": item.starts_at,
                "ends_at": item.ends_at,
                "status": item.status,
                "status_reason": item.status_reason,
                "equipment": [
                    {"name": request.equipment_name, "quantity": request.requested_qty}
                    for request in item.equipment
                ],
            }
            for item in booked
        ],
        "entries": [
            {
                "created_at": row.created_at,
                "facility": areas[row.facility_id],
                "direction": row.direction,
                "method": row.method,
                "result": row.result,
                "refusal_reason": row.refusal_reason,
            }
            for row in entries
        ],
        "subscriptions": [
            {
                "subscription_id": item.subscription_id,
                "type": item.subscription_type,
                "plan": money[item.subscription_id].plan_name,
                "starts_on": item.starts_on,
                "ends_on": item.ends_on,
                "status": item.status,
                "package_hours": item.package_hours,
                "price": money[item.subscription_id].price,
            }
            for item in own
        ],
        "payments": [
            {
                "subscription_id": item.subscription_id,
                "paid_at": payment.paid_at,
                "amount": payment.amount,
                "method": payment.method,
            }
            for item in own
            for payment in money[item.subscription_id].payments
        ],
        "makeup_hours": subscriptions.get_makeup_hours(session, member.user_id),
        "assignments": [
            {
                "equipment": item["equipment"]["name"],
                "quantity": item["quantity"],
                "returned_qty": item["returned_qty"],
                "issue_date": item["issue_date"],
                "due_date": item["due_date"],
                "return_date": item["return_date"],
                "status": item["status"],
            }
            for item in history["assignments"]
        ],
        "notifications": [
            {"created_at": row.created_at, "title": row.title, "message": row.message}
            for row in notifications.list_for_export(session, member.user_id)
        ],
        "erasure_requests": [
            {
                "created_at": row.created_at,
                "status": row.status,
                "reason": row.reason,
                "decision_reason": row.decision_reason,
            }
            for row in repository.requests_of(session, member.user_id)
        ],
    }
