"""Payment status responses (P3-L2, #126)."""

from pydantic import BaseModel, ConfigDict

from app.core.time import UtcDateTime
from app.modules.subscriptions.models import PaymentStatus


class PaymentOut(BaseModel):
    """Payment state of one subscription after it was marked paid."""

    model_config = ConfigDict(from_attributes=True)

    subscription_id: int
    payment_status: PaymentStatus
    paid_at: UtcDateTime | None
    paid_marked_by: int | None
