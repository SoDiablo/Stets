"""Safe delete (#178): the Yönetici may delete a record that was never used, nothing else.

A module registers a `Rule` for each of its record kinds; `app/modules/deletion/router.py` offers
them. "Used" = one of:
- a row of any table points to the record through a foreign key (new tables are covered too);
- the audit log has an entry for it other than its creation, or a notification names it
  (`entity_type` / `entity_id`, no foreign key);
- the rule's own `used` check says so.
Rows that were written together with the record (the opening stock movement of a product) are
listed in `created_with`: they do not count and go with it.

Payments, notes, audit log, reservations, entries, zimmet and history have no rule and are never
deletable.

This is the only code that deletes rows (tests/core/test_no_delete.py).
"""

import enum
from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass, field
from typing import Any

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.core import audit
from app.core.audit import AuditAction
from app.core.database import Base
from app.core.errors import ConflictError, NotFoundError
from app.core.models import User

USED = "Bu kayıt kullanıldığı için silinemez. Pasif yapabilirsiniz."


class Kind(enum.StrEnum):
    """The `{kind}` of `DELETE /records/{kind}/{id}`."""

    PLAN = "plans"
    USER = "users"
    FACILITY = "facilities"
    CATEGORY = "categories"
    EQUIPMENT = "equipment"
    GATE = "gates"
    CLOSURE = "closures"
    MAINTENANCE_PLAN = "maintenance-plans"


# Which of these records are used. Runs in the caller's transaction.
UsedCheck = Callable[[Session, Collection[int]], set[int]]


def _nothing_used(_session: Session, _ids: Collection[int]) -> set[int]:
    return set()


@dataclass(frozen=True)
class Rule:
    model: type[Any]
    entity: str  # entity_type in the audit log and the notifications
    name: str = "name"  # the column a person knows the record by
    creation: frozenset[AuditAction] = frozenset()  # audit entries of the creation itself
    used: UsedCheck = _nothing_used
    # Table name -> condition of the rows that belong to the creation of the record.
    created_with: Mapping[str, Callable[[sa.Table], sa.ColumnElement[bool]]] = field(
        default_factory=dict
    )
    used_message: Callable[[Any], str] = lambda _row: USED
    hidden: frozenset[str] = frozenset()  # columns that never go into the audit snapshot
    # Runs after the row is gone, in the same transaction (a member's own person record).
    after: Callable[[Session, User, Any], None] | None = None


_rules: dict[Kind, Rule] = {}


def register(kind: Kind, rule: Rule) -> None:
    """Called by the module that owns the table, when its service is imported."""
    _rules[kind] = rule


def _references(rule: Rule) -> list[tuple[sa.Table, sa.Column[Any]]]:
    target = rule.model.__table__
    return [
        (table, key.parent)
        for table in Base.metadata.sorted_tables
        for key in table.foreign_keys
        if key.column.table is target
    ]


def used_ids(session: Session, rule: Rule, ids: Collection[int]) -> set[int]:
    """Which of the records were used."""
    used = set(rule.used(session, ids))
    for table, column in _references(rule):
        statement = sa.select(column).distinct().where(column.in_(ids))
        own = rule.created_with.get(table.name)
        if own is not None:
            # IS NOT TRUE, not NOT: a NULL column must count as use.
            statement = statement.where(own(table).is_not(sa.true()))
        used |= set(session.scalars(statement))
    # The audit log and the notifications name a record without a foreign key.
    for table in Base.metadata.sorted_tables:
        if not {"entity_type", "entity_id"} <= set(table.c.keys()):
            continue
        statement = (
            sa.select(table.c.entity_id)
            .distinct()
            .where(table.c.entity_type == rule.entity, table.c.entity_id.in_(ids))
        )
        if "action" in table.c:
            statement = statement.where(table.c.action.not_in([a.value for a in rule.creation]))
        used |= set(session.scalars(statement))
    return used


def deletable_ids(session: Session, kind: Kind, ids: Collection[int]) -> list[int]:
    """The records that may be deleted now: they exist and were never used."""
    rule = _rules[kind]
    key = sa.inspect(rule.model).primary_key[0]
    existing = set(session.scalars(sa.select(key).where(key.in_(ids))))
    return sorted(existing - used_ids(session, rule, ids))


def remove_row(session: Session, actor: User, rule: Rule, row: Any) -> None:
    """Delete one checked row and the rows written with it; a snapshot goes into the audit log.

    No commit. The database has the last word: every foreign key is RESTRICT, so a use that was
    added in the meantime makes this fail (409, core/errors.py) and everything is rolled back.
    """
    record_id = sa.inspect(row).identity[0]
    snapshot = {
        column.key: getattr(row, column.key)
        for column in sa.inspect(rule.model).column_attrs
        if column.key not in rule.hidden
    }
    for table, column in _references(rule):
        if table.name in rule.created_with:
            session.execute(
                table.delete().where(column == record_id, rule.created_with[table.name](table))
            )
    session.delete(row)
    session.flush()
    audit.log(
        session,
        actor.user_id,
        AuditAction.RECORD_DELETED,
        rule.entity,
        record_id,
        {"name": snapshot[rule.name], "record": snapshot},
    )


def remove_unused(session: Session, actor: User, kind: Kind, record_id: int) -> None:
    """Delete one record that was never used. One transaction."""
    rule = _rules[kind]
    row = session.get(rule.model, record_id, with_for_update=True)
    if row is None:
        raise NotFoundError()
    if used_ids(session, rule, [record_id]):
        raise ConflictError(rule.used_message(row))
    remove_row(session, actor, rule, row)
    if rule.after is not None:
        rule.after(session, actor, row)
    session.commit()
