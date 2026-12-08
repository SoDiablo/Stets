"""Authentication tables. Owner: Kusai."""

from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import MYSQL_TABLE_OPTIONS, Base, IdType, restrict_fk


class PasswordResetToken(Base):
    """One-time password-reset token (FR-05). Only the SHA-256 hash of the token is stored."""

    __tablename__ = "password_reset_tokens"
    __table_args__ = (MYSQL_TABLE_OPTIONS,)

    token_id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(IdType, restrict_fk("users.user_id"), nullable=False)
    token_hash: Mapped[str] = mapped_column(sa.String(64), unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(sa.DateTime, nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(sa.DateTime)
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime, nullable=False, server_default=sa.func.current_timestamp()
    )
