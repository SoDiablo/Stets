"""#178: KVKK (approved by Kusai).

New tables `privacy_settings` (the facility's contact data shown in the texts) and
`privacy_erasure_requests`; three nullable columns on `users`, so the existing rows keep working.

Downgrade refuses while there is anything it would lose: a saved facility contact, a request, a
member's confirmation of the Aydınlatma Metni, or an anonymized account.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.mysql import BIGINT

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ID = BIGINT(unsigned=True)
OPTIONS = {
    "mysql_engine": "InnoDB",
    "mysql_charset": "utf8mb4",
    "mysql_collate": "utf8mb4_turkish_ci",
}
USER_COLUMNS = ("privacy_notice_version", "privacy_notice_at", "anonymized_at")
DATA_IN_USE = sa.text(
    "SELECT EXISTS (SELECT 1 FROM privacy_settings)"
    " OR EXISTS (SELECT 1 FROM privacy_erasure_requests)"
    " OR EXISTS (SELECT 1 FROM users"
    " WHERE privacy_notice_version IS NOT NULL OR anonymized_at IS NOT NULL)"
)


def _user_fk(table: str, column: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [column],
        ["users.user_id"],
        name=op.f(f"fk_{table}_{column}_users"),
        ondelete="RESTRICT",
        onupdate="RESTRICT",
    )


def upgrade() -> None:
    op.add_column("users", sa.Column("privacy_notice_version", sa.String(20)))
    op.add_column("users", sa.Column("privacy_notice_at", sa.DateTime()))
    op.add_column("users", sa.Column("anonymized_at", sa.DateTime()))
    op.create_table(
        "privacy_settings",
        sa.Column("settings_id", ID, autoincrement=False, nullable=False),
        sa.Column("controller_name", sa.String(150), nullable=False),
        sa.Column("controller_address", sa.String(300), nullable=False),
        sa.Column("controller_email", sa.String(190), nullable=False),
        sa.Column("updated_by", ID, nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("settings_id = 1", name=op.f("ck_privacy_settings_single_row")),
        _user_fk("privacy_settings", "updated_by"),
        sa.PrimaryKeyConstraint("settings_id", name=op.f("pk_privacy_settings")),
        **OPTIONS,
    )
    op.create_table(
        "privacy_erasure_requests",
        sa.Column("request_id", ID, autoincrement=True, nullable=False),
        sa.Column("member_user_id", ID, nullable=False),
        sa.Column("reason", sa.String(500)),
        sa.Column(
            "status",
            sa.Enum("BEKLIYOR", "ONAYLANDI", "REDDEDILDI", name="erasurestatus"),
            server_default="BEKLIYOR",
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("decided_by", ID),
        sa.Column("decided_at", sa.DateTime()),
        sa.Column("decision_reason", sa.String(500)),
        sa.CheckConstraint(
            "(status = 'BEKLIYOR') = (decided_at IS NULL)",
            name=op.f("ck_privacy_erasure_requests_decided_when_not_waiting"),
        ),
        _user_fk("privacy_erasure_requests", "member_user_id"),
        _user_fk("privacy_erasure_requests", "decided_by"),
        sa.PrimaryKeyConstraint("request_id", name=op.f("pk_privacy_erasure_requests")),
        **OPTIONS,
    )


def downgrade() -> None:
    # Checked first: MySQL cannot roll back DDL.
    if op.get_bind().scalar(DATA_IN_USE):
        raise RuntimeError(
            "0007 cannot be downgraded while there are KVKK settings, requests, confirmations or "
            "anonymized accounts"
        )
    op.drop_table("privacy_erasure_requests")
    op.drop_table("privacy_settings")
    for column in reversed(USER_COLUMNS):
        op.drop_column("users", column)
