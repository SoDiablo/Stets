"""KVKK: database access (#178). Only this module's service imports it."""

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.modules.privacy.models import ErasureRequest, ErasureStatus, PrivacySettings

SETTINGS_ID = 1


def get_settings(session: Session, *, for_update: bool = False) -> PrivacySettings | None:
    return session.get(PrivacySettings, SETTINGS_ID, with_for_update=for_update)


def add[Model](session: Session, row: Model) -> Model:
    session.add(row)
    session.flush()
    return row


def latest_request(session: Session, member_user_id: int) -> ErasureRequest | None:
    return session.scalar(
        select(ErasureRequest)
        .where(ErasureRequest.member_user_id == member_user_id)
        .order_by(ErasureRequest.request_id.desc())
        .limit(1)
    )


def get_request(session: Session, request_id: int, *, for_update: bool = False):
    return session.get(
        ErasureRequest, request_id, with_for_update=for_update, populate_existing=for_update
    )


def requests_query(status: ErasureStatus | None) -> Select[tuple[ErasureRequest]]:
    """Waiting ones first, then the newest."""
    statement = select(ErasureRequest).order_by(
        ErasureRequest.status != ErasureStatus.BEKLIYOR, ErasureRequest.request_id.desc()
    )
    return statement if status is None else statement.where(ErasureRequest.status == status)


def requests_of(session: Session, member_user_id: int) -> list[ErasureRequest]:
    statement = select(ErasureRequest).where(ErasureRequest.member_user_id == member_user_id)
    return list(session.scalars(statement.order_by(ErasureRequest.request_id)))
