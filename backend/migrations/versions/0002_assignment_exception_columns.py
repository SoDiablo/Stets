"""Store one-use BR-09 manager exceptions on overdue assignments."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mysql

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "assignments",
        sa.Column("exception_by_user_id", mysql.BIGINT(unsigned=True), nullable=True),
    )
    op.add_column(
        "assignments", sa.Column("exception_reason", sa.String(length=500), nullable=True)
    )
    op.add_column("assignments", sa.Column("exception_at", sa.DateTime(), nullable=True))
    op.add_column(
        "assignments",
        sa.Column("exception_consumed_at", sa.DateTime(), nullable=True),
    )
    op.create_foreign_key(
        "fk_assignments_exception_by_user_id_users",
        "assignments",
        "users",
        ["exception_by_user_id"],
        ["user_id"],
        onupdate="RESTRICT",
        ondelete="RESTRICT",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_assignments_exception_by_user_id_users", "assignments", type_="foreignkey"
    )
    op.drop_column("assignments", "exception_consumed_at")
    op.drop_column("assignments", "exception_at")
    op.drop_column("assignments", "exception_reason")
    op.drop_column("assignments", "exception_by_user_id")
