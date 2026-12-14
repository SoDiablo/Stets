from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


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
    created_at: datetime
