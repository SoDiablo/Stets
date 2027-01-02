"""User management (FR-04, BR-16, BR-17, FR-42) and member accounts (P3-K1). Owner: Kusai.

- A used account is never deleted, only made passive (BR-16); a never-used one can be (#178).
  A passive user cannot log in, and an open session ends on the next request
  (`core.security.current_user`).
- A Yönetici cannot make their own account passive or change their own role, so the system always
  keeps an active Yönetici (team policy D-29, approved by Kusai 2026-12-09).
- Each change writes one audit row per action in the same transaction (integration-map §5).
"""

import math
import secrets
from collections import defaultdict
from collections.abc import Collection
from datetime import datetime, timedelta
from threading import Lock
from typing import Any

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.core import audit, deletion
from app.core.audit import AuditAction, current_client_ip
from app.core.errors import (
    BusinessRuleError,
    ConflictError,
    NotFoundError,
    TooManyRequestsError,
    ValidationFailedError,
)
from app.core.models import Role, RoleName, User
from app.core.pagination import Page, PageParams, apply_sort, paginate
from app.core.privacy import NOTICE_VERSION
from app.core.security import hash_password
from app.core.time import utc_now
from app.modules.assignments import service as assignments
from app.modules.users import photo, repository
from app.modules.users.models import MemberPhoto
from app.modules.users.schemas import (
    MemberCreate,
    MemberFields,
    MemberRegister,
    MemberUpdate,
    UserCreate,
    UserUpdate,
)

ENTITY = "user"

EMAIL_TAKEN = "Bu e-posta adresi başka bir kullanıcıda kayıtlı."
OWN_STATUS = "Kendi hesabınızı pasife alamazsınız."
OWN_ROLE = "Kendi rolünüzü değiştiremezsiniz."
USER_NOT_FOUND = "Kullanıcı bulunamadı."
MEMBER_ROLE_NOT_HERE = "Üye hesapları bu ekrandan açılamaz."
MEMBER_PHONE_NOT_HERE = "Üyenin telefonu Üyeler ekranından düzenlenir."
MEMBER_NOT_FOUND = "Üye bulunamadı."
MEMBER_ROLE_FIXED = "Üye hesabının rolü değiştirilemez."


ANONYMIZED = "KVKK talebiyle anonimleştirilen hesap değiştirilemez."
USED_MEMBER = "Bu kayıt kullanıldığı için silinemez. KVKK talebi ile anonimleştirilebilir."
NOTICE_VERSION_CHANGED = "Aydınlatma Metni güncellendi. Sayfayı yenileyip yeni metni okuyun."


CONSENT_BY_MEMBER = "Üye kendisi onay verdi"
CONSENT_BY_STAFF = "Üyenin onayını personel doğruladı"
PHOTO_ACTIONS = (
    AuditAction.MEMBER_PHOTO_ADDED,
    AuditAction.MEMBER_PHOTO_CHANGED,
    AuditAction.MEMBER_PHOTO_REMOVED,
)


# --- Safe delete (#178) ------------------------------------------------------------------------


def _used_through_person(session: Session, user_ids: Collection[int]) -> set[int]:
    """Accounts whose person record has a zimmet."""
    account_of = repository.person_ids(session, user_ids)
    return {account_of[person_id] for person_id in assignments.persons_in_use(session, account_of)}


def _remove_own_person(session: Session, actor: User, user: User) -> None:
    """The person record opened with the account goes with it; a linked older one stays."""
    if user.person_id is not None and repository.created_own_person(session, user.user_id):
        assignments.remove_account_person(session, actor, user.person_id)


deletion.register(
    deletion.Kind.USER,
    deletion.Rule(
        User,
        ENTITY,
        name="full_name",
        creation=frozenset({AuditAction.USER_CREATED, *PHOTO_ACTIONS}),
        # The photo staff gave an unused member goes with the account (#189).
        created_with={"member_photos": lambda _table: sa.true()},
        used=_used_through_person,
        used_message=lambda user: (
            USED_MEMBER if user.role.role_name == RoleName.UYE else deletion.USED
        ),
        hidden=frozenset({"password_hash"}),
        after=_remove_own_person,
    ),
)


# --- KVKK (#178) -------------------------------------------------------------------------------


def lock_member(session: Session, user_id: int) -> User:
    user = repository.get_user(session, user_id, for_update=True)
    if user is None or user.role.role_name != RoleName.UYE:
        raise NotFoundError(MEMBER_NOT_FOUND)
    return user


def active_yonetici_ids(session: Session) -> list[int]:
    return repository.active_yonetici_ids(session)


def users_by_id(session: Session, user_ids: Collection[int]) -> dict[int, User]:
    return repository.users_by_id(session, user_ids)


def confirm_privacy_notice(session: Session, member: User, version: str) -> None:
    _check_notice_version(version)
    member.privacy_notice_version, member.privacy_notice_at = version, utc_now()
    session.commit()


def _check_notice_version(version: str) -> None:
    if version != NOTICE_VERSION:
        raise ValidationFailedError(
            {"privacy_notice_version": NOTICE_VERSION_CHANGED}, NOTICE_VERSION_CHANGED
        )


def anonymize_member(session: Session, member: User) -> tuple[str, list[int]]:
    """No personal data left on the locked account and its person record, and no way to log in.

    Returns the new name and the person's zimmet numbers. No commit: `privacy.service` does the
    rest of the KVKK request in the same transaction.
    """
    name = f"Silinmiş Üye #{member.user_id}"
    member.full_name = name
    member.phone = None
    if saved := repository.get_photo(session, member.user_id):
        repository.remove_photo(session, saved)
    member.email = f"silinmis-{member.user_id}@anonim.invalid"  # the column is NOT NULL, unique
    member.password_hash = hash_password(secrets.token_urlsafe(32))
    member.is_active = False
    member.session_version += 1
    member.anonymized_at = utc_now()
    assignment_ids = (
        []
        if member.person_id is None
        else assignments.anonymize_person(session, member.person_id, name)
    )
    session.flush()
    return name, assignment_ids


# --- Member photo (#189) -----------------------------------------------------------------------


def get_photo(session: Session, user_id: int) -> MemberPhoto | None:
    """The photo of a member; None when there is none. 404 for an account that is no member."""
    user = repository.get_user(session, user_id)
    if user is None or user.role.role_name != RoleName.UYE:
        raise NotFoundError(MEMBER_NOT_FOUND)
    return repository.get_photo(session, user_id)


def set_photo(
    session: Session, actor: User, user_id: int, content: bytes, *, consent: bool
) -> None:
    """Every new picture needs the member's consent, given by the member or confirmed by staff."""
    if not consent:
        raise photo.refused(photo.NO_CONSENT, "consent")
    image = photo.to_jpeg(content)
    member = lock_member(session, user_id)
    if member.anonymized_at is not None:
        raise ConflictError(ANONYMIZED)
    saved = repository.get_photo(session, user_id)
    action = AuditAction.MEMBER_PHOTO_CHANGED if saved else AuditAction.MEMBER_PHOTO_ADDED
    saved = saved or MemberPhoto(user_id=user_id)
    saved.image, saved.content_type = image, photo.CONTENT_TYPE
    saved.updated_by, saved.updated_at = actor.user_id, utc_now()
    saved.consent_by, saved.consent_at = saved.updated_by, saved.updated_at
    session.add(saved)
    given = CONSENT_BY_MEMBER if actor.user_id == user_id else CONSENT_BY_STAFF
    audit.log(session, actor.user_id, action, ENTITY, user_id, {"consent": given})
    session.commit()


def remove_photo(session: Session, actor: User, user_id: int) -> None:
    lock_member(session, user_id)
    if saved := repository.get_photo(session, user_id):
        repository.remove_photo(session, saved)
        audit.log(session, actor.user_id, AuditAction.MEMBER_PHOTO_REMOVED, ENTITY, user_id)
    session.commit()


def list_roles(session: Session) -> list[Role]:
    """Staff roles only: member accounts are opened with `create_member`, not here."""
    return [r for r in repository.list_roles(session) if r.role_name != RoleName.UYE]


def list_users(
    session: Session,
    params: PageParams,
    *,
    q: str | None = None,
    role: RoleName | None = None,
    is_active: bool | None = None,
    sort: str | None = None,
) -> Page[Any]:
    statement = apply_sort(
        repository.users_query(q, role, is_active),
        sort,
        repository.SORT_FIELDS,
        default="full_name",
    ).order_by(User.user_id)
    return paginate(session, statement, params)


def _role_or_400(session: Session, role_id: int) -> Role:
    role = repository.get_role(session, role_id)
    if role is None:
        raise ValidationFailedError({"role_id": "Geçersiz rol."})
    # A member account needs a phone and a person record: only `create_member` opens one.
    if role.role_name == RoleName.UYE:
        raise ValidationFailedError({"role_id": MEMBER_ROLE_NOT_HERE})
    return role


def _user_or_404(session: Session, user_id: int) -> User:
    user = repository.get_user(session, user_id, for_update=True)
    if user is None:
        raise NotFoundError(USER_NOT_FOUND)
    if user.anonymized_at is not None:
        raise ConflictError(ANONYMIZED)
    return user


def _ensure_email_free(session: Session, email: str, except_user_id: int | None = None) -> None:
    if repository.email_taken(session, email, except_user_id=except_user_id):
        raise ConflictError(EMAIL_TAKEN, details={"fields": {"email": EMAIL_TAKEN}})


def create_user(session: Session, actor: User, data: UserCreate) -> User:
    role = _role_or_400(session, data.role_id)
    _ensure_email_free(session, data.email)
    user = repository.add_user(
        session,
        User(
            full_name=data.full_name,
            email=data.email,
            phone=data.phone,
            role_id=role.role_id,
            password_hash=hash_password(data.password),
            is_active=True,
        ),
    )
    audit.log(
        session,
        actor.user_id,
        AuditAction.USER_CREATED,
        ENTITY,
        user.user_id,
        {"email": user.email, "role": role.role_name},
    )
    session.commit()
    return user


def update_user(session: Session, actor: User, user_id: int, data: UserUpdate) -> User:
    user = _user_or_404(session, user_id)
    sent = {field for field in data.model_fields_set if getattr(data, field) is not None}

    changes: dict[str, dict[str, Any]] = {}
    if "full_name" in sent and data.full_name != user.full_name:
        changes["full_name"] = {"old": user.full_name, "new": data.full_name}
    if "email" in sent and data.email != user.email:
        _ensure_email_free(session, data.email, except_user_id=user.user_id)  # type: ignore[arg-type]
        changes["email"] = {"old": user.email, "new": data.email}

    if "phone" in sent and data.phone != user.phone:
        if user.role.role_name == RoleName.UYE:
            raise ValidationFailedError({"phone": MEMBER_PHONE_NOT_HERE})
        changes["phone"] = {"old": user.phone, "new": data.phone}

    new_role: Role | None = None
    if "role_id" in sent and data.role_id != user.role_id:
        if user.user_id == actor.user_id:
            raise BusinessRuleError("BR-17", OWN_ROLE)
        if user.role.role_name == RoleName.UYE:
            raise ValidationFailedError({"role_id": MEMBER_ROLE_FIXED})
        new_role = _role_or_400(session, data.role_id)  # type: ignore[arg-type]

    if changes:
        for field, change in changes.items():
            setattr(user, field, change["new"])
        audit.log(session, actor.user_id, AuditAction.USER_UPDATED, ENTITY, user.user_id, changes)
    if new_role is not None:
        old_role = user.role.role_name
        user.role_id = new_role.role_id
        user.role = new_role
        audit.log(
            session,
            actor.user_id,
            AuditAction.USER_ROLE_CHANGED,
            ENTITY,
            user.user_id,
            {"old": old_role, "new": new_role.role_name},
        )
    session.commit()
    return user


def set_user_status(session: Session, actor: User, user_id: int, is_active: bool) -> User:
    user = _user_or_404(session, user_id)
    if user.user_id == actor.user_id and not is_active:
        raise BusinessRuleError("BR-16", OWN_STATUS)
    if user.is_active != is_active:
        user.is_active = is_active
        audit.log(
            session,
            actor.user_id,
            AuditAction.USER_STATUS_CHANGED,
            ENTITY,
            user.user_id,
            {"is_active": is_active},
        )
    session.commit()
    return user


# --- Members (P3-K1) ---------------------------------------------------------------------------


REGISTER_LIMIT = 5
REGISTER_WINDOW = timedelta(hours=1)
# shortcut: kept in this process's memory, move to the database if the API gets a second worker
_register_attempts: defaultdict[str, list[datetime]] = defaultdict(list)
_register_lock = Lock()


def limit_registrations(ip: str) -> None:
    """At most REGISTER_LIMIT well-formed registration requests per IP in REGISTER_WINDOW → 429.

    Requests for a taken e-mail count too, so the form cannot be used to test many addresses.
    """
    now = utc_now()
    with _register_lock:
        for key in list(_register_attempts):  # also forgets old addresses, so it cannot grow
            recent = [at for at in _register_attempts[key] if at > now - REGISTER_WINDOW]
            if recent:
                _register_attempts[key] = recent
            else:
                _register_attempts.pop(key)
        attempts = _register_attempts[ip]
        if len(attempts) < REGISTER_LIMIT:
            attempts.append(now)
            return
        minutes = math.ceil((attempts[0] + REGISTER_WINDOW - now).total_seconds() / 60)
    raise TooManyRequestsError(
        f"Bu ağdan çok fazla kayıt denemesi yapıldı. {minutes} dakika sonra tekrar deneyin.",
        details={"remaining_minutes": minutes},
    )


def register_member(session: Session, data: MemberRegister) -> User:
    """Self-registration: always a new person; an existing record is never matched or linked."""
    limit_registrations(current_client_ip() or "")
    _check_notice_version(data.privacy_notice_version)
    return _add_member(session, None, data, person_id=None)


def create_member(session: Session, actor: User, data: MemberCreate) -> User:
    return _add_member(session, actor, data, person_id=data.person_id)


def update_member(session: Session, actor: User, user_id: int, data: MemberUpdate) -> User:
    """Name and phone of the account and its person record, in one transaction."""
    member = lock_member(session, user_id)
    if member.anonymized_at is not None:
        raise ConflictError(ANONYMIZED)
    changes = {
        field: {"old": getattr(member, field), "new": value}
        for field, value in data.model_dump().items()
        if getattr(member, field) != value
    }
    for field, change in changes.items():
        setattr(member, field, change["new"])
    if changes:
        audit.log(session, actor.user_id, AuditAction.USER_UPDATED, ENTITY, user_id, changes)
    if member.person_id is not None:
        assignments.update_member_person(
            session,
            actor.user_id,
            member.person_id,
            full_name=data.full_name if "full_name" in changes else None,
            phone=data.phone,
        )
    session.commit()
    return member


def _add_member(
    session: Session, actor: User | None, data: MemberFields, *, person_id: int | None
) -> User:
    """Account, person record and audit rows in one transaction."""
    _ensure_email_free(session, data.email)
    role = repository.get_role_by_name(session, RoleName.UYE)
    user = repository.add_user(
        session,
        User(
            full_name=data.full_name,
            email=data.email,
            phone=data.phone,
            role_id=role.role_id,
            password_hash=hash_password(data.password),
            is_active=True,
            # Registration confirms the notice; staff cannot do it for the member, who is asked at
            # the first login.
            privacy_notice_version=NOTICE_VERSION if actor is None else None,
            privacy_notice_at=utc_now() if actor is None else None,
        ),
    )
    actor_id = actor.user_id if actor else user.user_id
    if person_id is None:
        person = assignments.create_member_person(session, actor_id, data.full_name, data.phone)
    else:
        person = assignments.link_member_person(session, actor_id, person_id, data.phone)
    user.person_id = person.person_id
    audit.log(
        session,
        actor_id,
        AuditAction.USER_CREATED,
        ENTITY,
        user.user_id,
        {
            "email": user.email,
            "role": role.role_name,
            "person_id": person.person_id,
            "existing_person": person_id is not None,
            "self_registered": actor is None,
        },
    )
    session.commit()
    return user
