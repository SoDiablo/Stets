"""#175: subscription plans, prices, payments and notes (approved by Kusai).

New tables `subscription_plans`, `subscription_payments` and `subscription_notes`; nullable price
columns on `subscriptions`, so the existing rows keep working unchanged. The four default plans are
added here (as the roles in 0001), so every installation has them at its first start; the prices
are example prices. The index on `audit_logs` is for the history of a subscription, which reads the
audit entries of one record.

Downgrade refuses while there is anything it would lose: a payment, a note, a subscription with a
plan or a price, or a plan that staff added or changed.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.mysql import BIGINT

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ID = BIGINT(unsigned=True)
MONEY = sa.Numeric(10, 2)
OPTIONS = {
    "mysql_engine": "InnoDB",
    "mysql_charset": "utf8mb4",
    "mysql_collate": "utf8mb4_turkish_ci",
}
SUBSCRIPTION_COLUMNS = (
    "plan_id",
    "list_price",
    "discount_percent",
    "custom_price",
    "price",
    "renewal_price",
    "renewal_discount_percent",
)
PRICE_CHECKS = {
    "discount_percent_range": "discount_percent BETWEEN 0 AND 100",
    "renewal_discount_percent_range": "renewal_discount_percent BETWEEN 0 AND 100",
    "one_price_rule": "discount_percent IS NULL OR custom_price IS NULL",
    "one_renewal_price_rule": "renewal_discount_percent IS NULL OR renewal_price IS NULL",
    "prices_not_negative": (
        "COALESCE(list_price, 0) >= 0 AND COALESCE(custom_price, 0) >= 0"
        " AND COALESCE(price, 0) >= 0 AND COALESCE(renewal_price, 0) >= 0"
    ),
}
DEFAULT_PLANS = (
    (
        "Sınırsız Aylık",
        "SINIRSIZ",
        "AYLIK",
        None,
        "1000.00",
        "Bir ay boyunca açık alanlara sınırsız giriş.",
    ),
    (
        "Sınırsız (tarih seçerek)",
        "SINIRSIZ",
        "SECILEN_TARIH",
        None,
        "1000.00",
        "Başlangıç ve bitiş günü seçilir; fiyat aylık ücrete göre hesaplanır.",
    ),
    (
        "Paket 8 Saat",
        "PAKET",
        "AYLIK",
        8,
        "600.00",
        "Bir ay içinde kullanılacak 8 saat; her randevu 1 saat düşer.",
    ),
    (
        "Sabit Saat (haftalık)",
        "SABIT_SAAT",
        "AYLIK",
        None,
        "800.00",
        "Her hafta aynı gün ve saatte, seçilen alanda 1 saat.",
    ),
)
DATA_IN_USE = sa.text(
    "SELECT EXISTS (SELECT 1 FROM subscription_payments)"
    " OR EXISTS (SELECT 1 FROM subscription_notes)"
    " OR EXISTS (SELECT 1 FROM subscriptions"
    " WHERE COALESCE(plan_id, list_price, price, renewal_price, renewal_discount_percent)"
    " IS NOT NULL)"
    " OR EXISTS (SELECT 1 FROM subscription_plans"
    " WHERE created_by IS NOT NULL OR updated_by IS NOT NULL)"
)


def _fk(table: str, column: str, target: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [column],
        [target],
        name=op.f(f"fk_{table}_{column}_{target.split('.')[0]}"),
        ondelete="RESTRICT",
        onupdate="RESTRICT",
    )


def _created_at() -> sa.Column:
    return sa.Column(
        "created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False
    )


def upgrade() -> None:
    plans = op.create_table(
        "subscription_plans",
        sa.Column("plan_id", ID, autoincrement=True, nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column(
            "subscription_type",
            sa.Enum("SINIRSIZ", "PAKET", "SABIT_SAAT", name="subscriptiontype"),
            nullable=False,
        ),
        sa.Column(
            "duration_kind", sa.Enum("AYLIK", "SECILEN_TARIH", name="durationkind"), nullable=False
        ),
        sa.Column("package_hours", sa.Integer()),
        sa.Column("price", MONEY, nullable=False),
        sa.Column("description", sa.String(500)),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("1"), nullable=False),
        sa.Column("sort_order", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "availability_kind",
            sa.Enum("SURESIZ", "BIR_AY", "TARIH_ARALIGI", name="availabilitykind"),
            server_default="SURESIZ",
            nullable=False,
        ),
        sa.Column("available_from", sa.Date()),
        sa.Column("available_until", sa.Date()),
        sa.Column("created_by", ID),
        _created_at(),
        sa.Column("updated_by", ID),
        sa.Column("updated_at", sa.DateTime()),
        sa.CheckConstraint("price > 0", name=op.f("ck_subscription_plans_price_positive")),
        sa.CheckConstraint(
            "(subscription_type = 'PAKET') = (package_hours IS NOT NULL)"
            " AND COALESCE(package_hours, 1) > 0",
            name=op.f("ck_subscription_plans_package_hours_for_package"),
        ),
        sa.CheckConstraint(
            "(availability_kind = 'SURESIZ' AND available_from IS NULL"
            " AND available_until IS NULL)"
            " OR (availability_kind <> 'SURESIZ' AND available_from IS NOT NULL"
            " AND available_until IS NOT NULL AND available_until >= available_from)",
            name=op.f("ck_subscription_plans_offer_period"),
        ),
        _fk("subscription_plans", "created_by", "users.user_id"),
        _fk("subscription_plans", "updated_by", "users.user_id"),
        sa.PrimaryKeyConstraint("plan_id", name=op.f("pk_subscription_plans")),
        sa.UniqueConstraint("name", name=op.f("uq_subscription_plans_name")),
        **OPTIONS,
    )
    op.bulk_insert(
        plans,
        [
            {
                "name": name,
                "subscription_type": subscription_type,
                "duration_kind": duration,
                "package_hours": hours,
                "price": price,
                "description": description,
                "sort_order": order,
            }
            for order, (name, subscription_type, duration, hours, price, description) in enumerate(
                DEFAULT_PLANS, start=1
            )
        ],
    )

    op.add_column("subscriptions", sa.Column("plan_id", ID))
    op.add_column("subscriptions", sa.Column("list_price", MONEY))
    op.add_column("subscriptions", sa.Column("discount_percent", sa.Numeric(5, 2)))
    op.add_column("subscriptions", sa.Column("custom_price", MONEY))
    op.add_column("subscriptions", sa.Column("price", MONEY))
    op.add_column("subscriptions", sa.Column("renewal_price", MONEY))
    op.add_column("subscriptions", sa.Column("renewal_discount_percent", sa.Numeric(5, 2)))
    op.create_foreign_key(
        op.f("fk_subscriptions_plan_id_subscription_plans"),
        "subscriptions",
        "subscription_plans",
        ["plan_id"],
        ["plan_id"],
        ondelete="RESTRICT",
        onupdate="RESTRICT",
    )
    for name, condition in PRICE_CHECKS.items():
        op.create_check_constraint(op.f(f"ck_subscriptions_{name}"), "subscriptions", condition)

    op.create_table(
        "subscription_payments",
        sa.Column("payment_id", ID, autoincrement=True, nullable=False),
        sa.Column("subscription_id", ID, nullable=False),
        sa.Column("amount", MONEY, nullable=False),
        sa.Column(
            "method", sa.Enum("NAKIT", "KART", "HAVALE", name="paymentmethod"), nullable=False
        ),
        sa.Column("note", sa.String(500)),
        sa.Column("paid_at", sa.DateTime(), nullable=False),
        sa.Column("recorded_by", ID, nullable=False),
        _created_at(),
        sa.Column("correction_of", ID),
        sa.CheckConstraint(
            "(correction_of IS NULL AND amount > 0) OR (correction_of IS NOT NULL AND amount < 0)",
            name=op.f("ck_subscription_payments_amount_sign"),
        ),
        _fk("subscription_payments", "subscription_id", "subscriptions.subscription_id"),
        _fk("subscription_payments", "recorded_by", "users.user_id"),
        _fk("subscription_payments", "correction_of", "subscription_payments.payment_id"),
        sa.PrimaryKeyConstraint("payment_id", name=op.f("pk_subscription_payments")),
        **OPTIONS,
    )
    op.create_index(op.f("ix_subscription_payments_paid_at"), "subscription_payments", ["paid_at"])
    op.create_table(
        "subscription_notes",
        sa.Column("note_id", ID, autoincrement=True, nullable=False),
        sa.Column("subscription_id", ID, nullable=False),
        sa.Column("note", sa.String(500), nullable=False),
        sa.Column("created_by", ID, nullable=False),
        _created_at(),
        _fk("subscription_notes", "subscription_id", "subscriptions.subscription_id"),
        _fk("subscription_notes", "created_by", "users.user_id"),
        sa.PrimaryKeyConstraint("note_id", name=op.f("pk_subscription_notes")),
        **OPTIONS,
    )
    op.create_index(
        op.f("ix_audit_logs_entity_id_entity_type"), "audit_logs", ["entity_id", "entity_type"]
    )


def downgrade() -> None:
    # Checked first: MySQL cannot roll back DDL.
    if op.get_bind().scalar(DATA_IN_USE):
        raise RuntimeError(
            "0006 cannot be downgraded while there are payments, notes, priced subscriptions or "
            "plans added or changed by staff"
        )
    op.drop_index(op.f("ix_audit_logs_entity_id_entity_type"), "audit_logs")
    op.drop_table("subscription_notes")
    op.drop_table("subscription_payments")
    for name in PRICE_CHECKS:
        op.drop_constraint(op.f(f"ck_subscriptions_{name}"), "subscriptions", type_="check")
    op.drop_constraint(
        op.f("fk_subscriptions_plan_id_subscription_plans"), "subscriptions", type_="foreignkey"
    )
    for column in reversed(SUBSCRIPTION_COLUMNS):
        op.drop_column("subscriptions", column)
    op.drop_table("subscription_plans")
