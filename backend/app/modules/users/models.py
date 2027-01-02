"""Photo of a member, for the visual check at the gate (#189). Owner: Kusai.

In the database, not on disk: the disk of the host is lost at every deploy. `User` is in core.
"""

from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.dialects.mysql import MEDIUMBLOB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import MYSQL_TABLE_OPTIONS, Base, IdType, restrict_fk


class MemberPhoto(Base):
    __tablename__ = "member_photos"
    __table_args__ = (MYSQL_TABLE_OPTIONS,)

    user_id: Mapped[int] = mapped_column(
        IdType, restrict_fk("users.user_id"), primary_key=True, autoincrement=False
    )
    image: Mapped[bytes] = mapped_column(MEDIUMBLOB, nullable=False)
    content_type: Mapped[str] = mapped_column(sa.String(50), nullable=False)
    updated_by: Mapped[int] = mapped_column(IdType, restrict_fk("users.user_id"), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(sa.DateTime, nullable=False)
    # Açık rıza (KVKK m. 5/1) for this picture: the member, or the staff member who confirmed that
    # the member agreed. It goes away together with the picture.
    consent_by: Mapped[int] = mapped_column(IdType, restrict_fk("users.user_id"), nullable=False)
    consent_at: Mapped[datetime] = mapped_column(sa.DateTime, nullable=False)
