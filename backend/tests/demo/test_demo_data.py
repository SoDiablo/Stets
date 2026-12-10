"""K3 (#30) structure: steps, readiness report, guards and the fictional data set. Owner: Kusai."""

from types import SimpleNamespace

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.models import User
from app.demo import __main__ as demo
from app.demo import data
from app.demo.readiness import DELIVERABLES
from app.seed import CATEGORY_NAMES, DEMO_USERS
from tests.factories import make_equipment

TEAM_FIRST_NAMES = ("Kusai", "Lina", "Hussam", "Hilana")


def test_report_has_one_line_per_step_with_its_state():
    lines = demo.report()

    assert len(lines) == len(demo.STEPS)
    assert lines[0].startswith("1. [hazır] Kullanıcılar")
    for line, step in zip(lines, demo.STEPS, strict=True):
        status, detail = step.status()
        assert f"[{status}]" in line
        if status == demo.WAITING:
            # names the issue and owner of at least one deliverable the step needs
            labels = [DELIVERABLES[key].label for key in step.needs]
            assert any(label in detail for label in labels), (step.title, detail)
            assert detail in line


def test_every_step_needs_known_deliverables():
    for step in demo.STEPS:
        assert all(key in DELIVERABLES for key in step.needs), step.title


def test_run_loads_only_the_ready_steps(db_session: Session):
    done = demo.run(db_session, "Demo-Parola-2026")

    ready = [step.title for step in demo.STEPS if step.status()[0] == demo.READY]
    assert done == ready
    emails = set(db_session.scalars(select(User.email)))
    assert {email for _, email, _ in DEMO_USERS} <= emails


def test_a_database_with_products_is_not_empty(db_session: Session):
    assert demo.database_is_empty(db_session)
    make_equipment(db_session)
    assert not demo.database_is_empty(db_session)


def test_refused_in_production(monkeypatch, capsys):
    monkeypatch.setattr(
        demo, "get_settings", lambda: SimpleNamespace(app_env="production", app_demo_password=None)
    )

    assert demo.main([]) == 1
    assert "APP_ENV=production" in capsys.readouterr().out


def test_check_only_prints(monkeypatch, capsys):
    monkeypatch.setattr(demo, "get_sessionmaker", lambda: (_ for _ in ()).throw(AssertionError))

    assert demo.main(["--check"]) == 0
    assert "Kullanıcılar" in capsys.readouterr().out


# --- The data set ---------------------------------------------------------------------------


def all_names() -> list[str]:
    return (
        [p.full_name for p in data.PERSONS]
        + [p.name for p in data.PRODUCTS]
        + [f.name for f in data.FACILITIES]
    )


def test_only_fictional_people():
    for name in all_names():
        assert not any(first in name for first in TEAM_FIRST_NAMES), name
    assert "@" not in " ".join(all_names())  # e-mail addresses only come from app.seed
    assert all(email.endswith("@stets.local") for _, email, _ in DEMO_USERS)


def test_references_inside_the_data_set_exist():
    products = {p.name: p for p in data.PRODUCTS}
    persons = {p.full_name for p in data.PERSONS}
    facilities = {f.name for f in data.FACILITIES}

    assert {p.category for p in data.PRODUCTS} <= set(CATEGORY_NAMES)
    assert {plan.facility for plan in data.PLANS} <= facilities
    for loan in data.LOANS:
        assert loan.person in persons and loan.product in products
        assert 0 < loan.quantity <= products[loan.product].quantity
        assert loan.due_in_days > -loan.issued_days_ago  # due date not before the issue date


def test_the_presentation_shows_every_dashboard_state():
    """Low stock, an overdue return, upcoming and overdue maintenance are all visible."""
    assert any(p.quantity <= p.min_stock for p in data.PRODUCTS)
    assert any(loan.due_in_days < 0 for loan in data.LOANS)
    due_in = [plan.period_days - plan.last_done_days_ago for plan in data.PLANS]
    assert any(0 <= days <= 3 for days in due_in)
    assert any(days < 0 for days in due_in)
