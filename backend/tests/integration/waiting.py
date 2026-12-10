"""Gate for end-to-end tests that need members' code (K2). Owner: Kusai.

    def test_assignment_flow(...):
        waits_for("L3", "L4", "L7", "H1", "H2")
        ...

While any listed deliverable is not merged, the test is skipped with a reason that names the
issue, the owner and the missing endpoint/function (see app/demo/readiness.py). As soon as all are
on the branch the test runs for real — nothing has to be switched on by hand.
Run `pytest tests/integration -rs` to see what each test waits for.
"""

import pytest

from app.demo.readiness import not_ready


def waits_for(*keys: str) -> None:
    missing = not_ready(*keys)
    if missing:
        pytest.skip("WAITS FOR " + " | ".join(missing))
