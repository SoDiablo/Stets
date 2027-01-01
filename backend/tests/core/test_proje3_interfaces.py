"""P3-F0 (#114): the cross-module interfaces exist with their safe defaults.

Each stub carries a `# STUB: P3-xx (#n)` marker; its owner replaces it and this test's expectation
in the owner's PR. P3-T (#134) checks that no marker is left.
"""

import re
from datetime import datetime
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError
from app.modules.access import entry_rules
from app.modules.access import stats as access_stats
from app.modules.facilities.facilities import service as facilities
from app.modules.reservations import service as reservations
from app.modules.reservations import stats as reservation_stats
from app.modules.subscriptions import service as subscriptions
from app.modules.subscriptions import stats as subscription_stats
from tests.factories import make_member

APP_DIR = Path(__file__).resolve().parents[2] / "app"
START = datetime(2027, 1, 5, 18)
END = datetime(2027, 1, 5, 19)

# Every stub F0 left, with the issue that fills it. Owners remove their line when they do.
EXPECTED_STUBS = {
    # Dashboard counts (P3-K5)
    ("modules/reservations/stats.py", "P3-H1 (#121)"),
    ("modules/reservations/stats.py", "P3-H3 (#123)"),
    ("modules/reservations/stats.py", "P3-Hi3 (#132)"),
    ("modules/subscriptions/stats.py", "P3-L2 (#126)"),
    ("modules/access/stats.py", "P3-H4 (#124)"),
    # Services
    ("modules/facilities/facilities/service.py", "P3-Hi3 (#132)"),
    ("modules/reservations/service.py", "P3-H1 (#121)"),
    ("modules/reservations/service.py", "P3-H2 (#122)"),
    ("modules/subscriptions/service.py", "P3-L1 (#125)"),
    ("modules/subscriptions/service.py", "P3-L2 (#126)"),
    ("modules/access/entry_rules.py", "P3-H4 (#124)"),
}


def stub_markers() -> set[tuple[str, str]]:
    found = set()
    for path in APP_DIR.rglob("*.py"):
        for match in re.finditer(r"# STUB: (P3-\w+ \(#\d+\))", path.read_text(encoding="utf-8")):
            found.add((path.relative_to(APP_DIR).as_posix(), match.group(1)))
    return found


def test_every_stub_marker_is_listed():
    assert stub_markers() == EXPECTED_STUBS


def test_stubs_allow_by_default(db_session: Session):
    assert reservations.is_slot_free(db_session, 1, START, END) is True
    assert facilities.is_closed(db_session, 1, START, END) is False
    assert subscriptions.consume_credit(db_session, 1, 1) is True
    assert (
        subscriptions.grant_credit(db_session, 1, subscriptions.CreditMovementType.TELAFI) is None
    )
    assert reservations.list_for_user(db_session, 1) == []
    with pytest.raises(NotFoundError):
        reservations.cancel(db_session, make_member(db_session), 1)
    assert subscriptions.get_active_for_user(db_session, 1) == []
    assert subscriptions.get_makeup_hours(db_session, 1) == 0
    assert (
        subscriptions.get_payment_status(db_session, 1)
        is subscriptions.PaymentStatus.ODEME_BEKLENIYOR
    )
    assert entry_rules.entry_decision(db_session, 1, 1).accepted is True
    assert entry_rules.exit_decision(db_session, 1, 1).accepted is True


def test_reservation_contracts_for_other_flows(db_session: Session):
    """P3-H1 (#121) fills these; P3-L1 (#125), P3-L5 (#129) and P3-Hi3 (#132) call them."""
    slots = [(START, END)]
    assert reservations.find_conflicts(db_session, 1, slots) == []
    # Not []: the caller would report reservations that were never saved.
    with pytest.raises(ConflictError):
        reservations.create_reservations_bulk(
            db_session,
            member_user_id=1,
            facility_id=1,
            slots=slots,
            created_by=1,
            subscription_id=1,
            source="fixed_slots",
        )
    assert reservations.release_reservations(db_session, subscription_id=1, reason="Test") == 0
    assert reservations.release_reservations(db_session, reservation_ids=[1], reason="Test") == 0
    assert (
        reservations.postpone_reservations(
            db_session, facility_id=1, starts_at=START, ends_at=END, reason="Test"
        )
        == []
    )
    assert reservations.list_for_report(db_session, reservations.ReservationReportFilters()) == []


def test_unfilled_dashboard_counts_are_none_not_zero(db_session: Session):
    assert reservation_stats.count_today(db_session) is None
    assert reservation_stats.count_pending_equipment_requests(db_session) is None
    assert reservation_stats.count_postponed(db_session) is None
    assert subscription_stats.count_payment_pending(db_session) is None
    assert access_stats.count_inside(db_session) is None


def test_area_types_are_shared_through_the_facilities_service():
    assert set(facilities.AreaType) > facilities.SUPPORT_AREA_TYPES
    assert facilities.AreaType.SOYUNMA_ODASI in facilities.SUPPORT_AREA_TYPES
