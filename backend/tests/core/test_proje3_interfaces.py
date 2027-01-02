"""P3-F0 (#114): the cross-module interfaces exist with their safe defaults.

Each stub carries a `# STUB: P3-xx (#n)` marker; its owner replaces it and this test's expectation
in the owner's PR. P3-T (#134) checks that no marker is left.
"""

import re
from datetime import datetime
from pathlib import Path

from app.modules.facilities.facilities import service as facilities

APP_DIR = Path(__file__).resolve().parents[2] / "app"
START = datetime(2027, 1, 5, 18)
END = datetime(2027, 1, 5, 19)

# Every stub F0 left, with the issue that fills it. Owners remove their line when they do.
# P3-L1 (#125) and P3-L2 (#126) filled the last subscription stubs.
EXPECTED_STUBS: set[tuple[str, str]] = set()


def stub_markers() -> set[tuple[str, str]]:
    found = set()
    for path in APP_DIR.rglob("*.py"):
        for match in re.finditer(r"# STUB: (P3-\w+ \(#\d+\))", path.read_text(encoding="utf-8")):
            found.add((path.relative_to(APP_DIR).as_posix(), match.group(1)))
    return found


def test_every_stub_marker_is_listed():
    assert stub_markers() == EXPECTED_STUBS


def test_area_types_are_shared_through_the_facilities_service():
    assert set(facilities.AreaType) > facilities.SUPPORT_AREA_TYPES
    assert facilities.AreaType.SOYUNMA_ODASI in facilities.SUPPORT_AREA_TYPES
