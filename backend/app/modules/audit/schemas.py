from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.core.time import UtcDateTime


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    audit_id: int
    user_id: int | None
    user_name: str | None
    user_role: str | None
    action: str
    entity_type: str
    entity_id: int | None
    details: dict[str, Any] | None
    ip_address: str | None
    created_at: UtcDateTime
    entity_label: str | None = Field(
        None,
        description="Name of the user the row is about (entity_type 'user'), if the user exists.",
    )
