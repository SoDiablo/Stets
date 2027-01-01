"""P3-Hi2 (#131): maintenance types per area type (approved by Kusai).

Only adds values to `maintenance_plans.maintenance_type`; the six existing values stay as they
are, no plan is changed and no data is moved. (`maintenance_records.maintenance_type` is a
varchar already.)

Downgrade removes the new values again, but refuses while a plan still uses one of them: MySQL
would otherwise turn such a value into '' (or fail in strict mode), losing data.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_VALUES = ("BICME", "HAVALANDIRMA", "GUBRELEME", "SULAMA", "CIM_EKIMI", "ILACLAMA")
NEW_VALUES = (
    "ZEMIN_TEMIZLIGI",
    "CIZGI_ZEMIN_BOYAMA",
    "FILE_KONTROLU",
    "POTA_KONTROLU",
    "SU_ANALIZI",
    "FILTRE_TEMIZLIGI",
    "HIJYEN_DEZENFEKSIYON",
    "CIHAZ_BAKIMI",
    "TESISAT_KONTROLU",
)
OLD_TYPE = sa.Enum(*OLD_VALUES, name="maintenancetype")
NEW_TYPE = sa.Enum(*OLD_VALUES, *NEW_VALUES, name="maintenancetype")

NEW_VALUES_IN_USE = sa.text(
    "SELECT EXISTS (SELECT 1 FROM maintenance_plans WHERE maintenance_type IN :values)"
).bindparams(sa.bindparam("values", expanding=True))


def upgrade() -> None:
    op.alter_column(
        "maintenance_plans",
        "maintenance_type",
        existing_type=OLD_TYPE,
        type_=NEW_TYPE,
        existing_nullable=False,
    )


def downgrade() -> None:
    # Checked first: MySQL cannot roll back DDL.
    if op.get_bind().scalar(NEW_VALUES_IN_USE, {"values": list(NEW_VALUES)}):
        raise RuntimeError(
            "0005 cannot be downgraded while maintenance plans use the new maintenance types"
        )
    op.alter_column(
        "maintenance_plans",
        "maintenance_type",
        existing_type=NEW_TYPE,
        type_=OLD_TYPE,
        existing_nullable=False,
    )
