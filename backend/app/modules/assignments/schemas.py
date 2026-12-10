"""Assignments (persons, assignments, returns, exceptions) — request/response schemas.

Owner: Hussam (HUSSAM-ALSHARIF). Filled by: M2-HUS-01 (persons), M2-HUS-02 (assignment),
M2-HUS-03 (returns), M2-HUS-04 (overdue), M2-HUS-05 (exceptions), M2-HUS-06 (history).

Field names and shapes follow api-contracts §5; Turkish messages (NFR-09).
"""

from pydantic import BaseModel, ConfigDict, Field

from app.modules.assignments.models import PersonType


class PersonOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    person_id: int
    full_name: str
    person_type: PersonType
    team_unit: str | None
    phone: str | None
    is_active: bool


class PersonCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    full_name: str = Field(min_length=1, max_length=120)
    person_type: PersonType
    team_unit: str | None = Field(default=None, max_length=120)
    phone: str | None = Field(default=None, max_length=30)


class PersonUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    full_name: str | None = Field(default=None, min_length=1, max_length=120)
    person_type: PersonType | None = None
    team_unit: str | None = Field(default=None, max_length=120)
    phone: str | None = Field(default=None, max_length=30)


class PersonStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    is_active: bool
