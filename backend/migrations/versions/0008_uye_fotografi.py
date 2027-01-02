"""#189: member photos (approved by Kusai).

One new table, `member_photos`, each photo with its consent; nothing else changes. Downgrade
refuses while there are photos.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.mysql import BIGINT, MEDIUMBLOB

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ID = BIGINT(unsigned=True)


def _user_fk(column: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [column],
        ["users.user_id"],
        name=op.f(f"fk_member_photos_{column}_users"),
        ondelete="RESTRICT",
        onupdate="RESTRICT",
    )


def upgrade() -> None:
    op.create_table(
        "member_photos",
        sa.Column("user_id", ID, autoincrement=False, nullable=False),
        sa.Column("image", MEDIUMBLOB(), nullable=False),
        sa.Column("content_type", sa.String(50), nullable=False),
        sa.Column("updated_by", ID, nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("consent_by", ID, nullable=False),
        sa.Column("consent_at", sa.DateTime(), nullable=False),
        _user_fk("user_id"),
        _user_fk("updated_by"),
        _user_fk("consent_by"),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_member_photos")),
        mysql_engine="InnoDB",
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_turkish_ci",
    )


def downgrade() -> None:
    # Checked first: MySQL cannot roll back DDL.
    if op.get_bind().scalar(sa.text("SELECT EXISTS (SELECT 1 FROM member_photos)")):
        raise RuntimeError("0008 cannot be downgraded while there are member photos")
    op.drop_table("member_photos")
