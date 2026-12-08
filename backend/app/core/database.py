"""Database configuration: declarative base, shared column helpers, engine and sessions.

Every connection uses utf8mb4 with the utf8mb4_turkish_ci collation and the UTC time zone,
so string comparisons follow Turkish rules (i/İ, ı/I) and CURRENT_TIMESTAMP is stored in UTC.
"""

import enum
from collections.abc import Iterator
from functools import lru_cache
from typing import Any

import sqlalchemy as sa
from sqlalchemy import URL, Engine, MetaData, create_engine, event
from sqlalchemy.dialects.mysql import BIGINT
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import Settings, get_settings

CHARSET = "utf8mb4"
COLLATION = "utf8mb4_turkish_ci"

# Applied to every table (`__table_args__`); a schema test checks that no table deviates.
MYSQL_TABLE_OPTIONS = {
    "mysql_engine": "InnoDB",
    "mysql_charset": CHARSET,
    "mysql_collate": COLLATION,
}

# Deterministic constraint names, so migrations are reproducible on every machine.
NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


# Primary and foreign keys: auto-increment BIGINT UNSIGNED everywhere (types must match on FKs).
IdType = BIGINT(unsigned=True)


def restrict_fk(target: str) -> sa.ForeignKey:
    """Foreign key with RESTRICT on delete and update (business records are never deleted)."""
    return sa.ForeignKey(target, ondelete="RESTRICT", onupdate="RESTRICT")


def enum_type(enum_cls: type[enum.Enum]) -> sa.Enum:
    """Native MySQL ENUM storing the ASCII code (the enum *value*)."""
    return sa.Enum(
        enum_cls,
        values_callable=lambda members: [member.value for member in members],
        validate_strings=True,
    )


def build_url(settings: Settings, database: str | None = None) -> URL:
    """Connection URL; `database` defaults to DB_NAME. Pass "" for a server-level connection."""
    name = settings.db_name if database is None else database
    return URL.create(
        "mysql+pymysql",
        username=settings.db_user,
        password=settings.db_password.get_secret_value(),
        host=settings.db_host,
        port=settings.db_port,
        database=name or None,
    )


def create_db_engine(url: URL) -> Engine:
    engine = create_engine(
        url,
        connect_args={"charset": CHARSET, "collation": COLLATION},
        pool_pre_ping=True,
        pool_recycle=3600,
    )
    # SQLAlchemy's MySQL dialect runs a plain `SET NAMES utf8mb4` on every new connection, which
    # resets collation_connection to the server default (utf8mb4_0900_ai_ci) and silently breaks
    # Turkish comparisons of literals and parameters. This listener runs after the dialect's own
    # hook and restores the Turkish collation; it also stores CURRENT_TIMESTAMP in UTC.
    event.listen(engine, "connect", _configure_session)
    return engine


def _configure_session(dbapi_connection: Any, _connection_record: Any) -> None:
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute(f"SET NAMES {CHARSET} COLLATE {COLLATION}")
        cursor.execute("SET time_zone = '+00:00'")
    finally:
        cursor.close()


@lru_cache
def get_engine() -> Engine:
    return create_db_engine(build_url(get_settings()))


@lru_cache
def get_sessionmaker() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    """FastAPI dependency: one session per request; services decide when to commit."""
    session = get_sessionmaker()()
    try:
        yield session
    finally:
        session.close()
