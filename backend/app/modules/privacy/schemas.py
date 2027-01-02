"""KVKK: requests and responses (#178). Owner: Kusai."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.core.time import UtcDateTime
from app.modules.privacy.models import ErasureStatus


def _text(max_length: int):
    return Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=max_length)
    ]


class NoticeOut(BaseModel):
    """What the public text pages need: the version and who is responsible for the data."""

    version: str
    controller_name: str
    controller_address: str
    controller_email: str


class SettingsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    controller_name: _text(150)
    controller_address: _text(300)
    controller_email: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, max_length=190, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
        ),
    ]


class NoticeConfirm(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: str = Field(min_length=1, max_length=20)


class ErasureCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str | None = Field(default=None, max_length=500)


class ErasureApprove(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str | None = Field(default=None, max_length=500)


class ErasureReject(BaseModel):
    """The member reads the reason."""

    model_config = ConfigDict(extra="forbid")

    reason: _text(500)


class MyErasureRequest(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    status: ErasureStatus
    reason: str | None
    created_at: UtcDateTime
    decided_at: UtcDateTime | None
    decision_reason: str | None


class MyData(BaseModel):
    full_name: str
    email: str
    phone: str | None
    created_at: UtcDateTime
    privacy_notice_version: str | None
    privacy_notice_at: UtcDateTime | None
    open_assignments: int  # a request cannot be approved while there is one
    erasure_request: MyErasureRequest | None  # the newest one


class ErasureRequestOut(MyErasureRequest):
    request_id: int
    member_user_id: int
    member_name: str
    decided_by_name: str | None
    open_assignments: int
