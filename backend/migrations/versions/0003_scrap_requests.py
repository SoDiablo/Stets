"""Add scrap approval requests for CR-4."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mysql

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "scrap_requests",
        sa.Column("request_id", mysql.BIGINT(unsigned=True), primary_key=True, autoincrement=True),
        sa.Column("fault_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("equipment_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(1000), nullable=False),
        sa.Column("requested_by", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column(
            "requested_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.Column(
            "status",
            sa.Enum("BEKLIYOR", "ONAYLANDI", "REDDEDILDI", name="scraprequeststatus"),
            nullable=False,
            server_default="BEKLIYOR",
        ),
        sa.Column("decided_by", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("decided_at", sa.DateTime(), nullable=True),
        sa.Column("decision_note", sa.String(1000), nullable=True),
        sa.ForeignKeyConstraint(
            ["fault_id"], ["fault_reports.fault_id"], ondelete="RESTRICT", onupdate="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["equipment_id"], ["equipment.equipment_id"], ondelete="RESTRICT", onupdate="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["requested_by"], ["users.user_id"], ondelete="RESTRICT", onupdate="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["decided_by"], ["users.user_id"], ondelete="RESTRICT", onupdate="RESTRICT"
        ),
        sa.Index("ix_scrap_requests_status", "status"),
        mysql_engine="InnoDB",
    )


def downgrade() -> None:
    op.drop_table("scrap_requests")
