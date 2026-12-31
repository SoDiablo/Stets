"""P3-F0 (#114): the cross-module interfaces exist with their safe defaults.

Each stub carries a `# STUB: P3-xx (#n)` marker; its owner replaces it and this test's expectation
in the owner's PR. P3-T (#134) checks that no marker is left.
"""

import re
from datetime import datetime
from pathlib import Path

from sqlalchemy.orm import Session

from app.modules.access import service as access
from app.modules.facilities.facilities import service as facilities
from app.modules.notifications import service as notifications
from app.modules.reservations import service as reservations
from app.modules.subscriptions import service as subscriptions

APP_DIR = Path(__file__).resolve().parents[2] / "app"
START = datetime(2027, 1, 5, 18)
END = datetime(2027, 1, 5, 19)

# Every stub F0 left, with the issue that fills it. Owners remove their line when they do.
EXPECTED_STUBS = {
    ("modules/facilities/facilities/service.py", "P3-Hi3 (#132)"),
    ("modules/notifications/service.py", "P3-K3 (#117)"),
    ("modules/reservations/service.py", "P3-H1 (#121)"),
    ("modules/subscriptions/service.py", "P3-L1 (#125)"),
    ("modules/access/service.py", "P3-H4 (#124)"),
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
    assert notifications.notify_user(db_session, 1, "Başlık", "Mesaj") is None
    for check in (access.check_in, access.check_out):
        assert check(db_session, 1, 1, access.AccessMethod.QR_OKUT).accepted is True


def test_area_types_are_shared_through_the_facilities_service():
    assert set(facilities.AreaType) > facilities.SUPPORT_AREA_TYPES
    assert facilities.AreaType.SOYUNMA_ODASI in facilities.SUPPORT_AREA_TYPES
