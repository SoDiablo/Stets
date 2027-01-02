"""Editing, notes and history of a subscription (#175): requests and responses."""

import enum

from pydantic import BaseModel, ConfigDict

from app.core.time import UtcDateTime
from app.modules.subscriptions.schemas import PriceRules, Text500


class PriceUpdate(PriceRules):
    """The sent groups change: this period (`discount_percent` / `custom_price`) and the next one
    (`renewal_discount_percent` / `renewal_price`). Both of a group empty = the plan's price."""


class NoteCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    note: Text500


class CloseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: Text500


class HistoryKind(enum.StrEnum):
    ODEME = "ODEME"
    SAAT = "SAAT"
    NOT = "NOT"
    DEGISIKLIK = "DEGISIKLIK"


class HistoryEvent(BaseModel):
    at: UtcDateTime
    kind: HistoryKind
    text: str
    # Who did it; None for the system, and always None for the member.
    actor: str | None
    subscription_id: int | None  # None: make-up hours of the account
    subscription_name: str | None
