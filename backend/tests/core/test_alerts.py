"""raise_alert / resolve_alerts with the duplicate guard (FR-12–FR-15, FR-21, FR-30; M1-KUS-03)."""

from datetime import UTC, date, datetime

import pytest
from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session

from app.core.alerts import raise_alert, resolve_alerts
from app.core.models import Alert, AlertStatus, AlertType, Role, User
from app.core.time import frozen_time
from app.modules.assignments.models import Assignment, Person, PersonType
from app.modules.facilities.facilities.models import Facility
from app.modules.facilities.maintenance.models import MaintenancePlan, MaintenanceType
from app.modules.inventory.models import Category, Equipment, TrackType

DUSUK = AlertType.DUSUK_STOK
YAKLASIYOR = AlertType.BAKIM_YAKLASIYOR
GECIKTI = AlertType.BAKIM_GECIKTI


@pytest.fixture
def targets(db_session: Session) -> dict[str, int]:
    role_id = db_session.scalar(select(Role.role_id).where(Role.role_name == "DEPO_SORUMLUSU"))
    user = User(role_id=role_id, full_name="Ahmet Demir", email="a@stets.local", password_hash="x")
    category = Category(category_name="Uyarı Testi")
    db_session.add_all([user, category])
    db_session.flush()
    ball = Equipment(
        category_id=category.category_id,
        name="Futbol Topu",
        track_type=TrackType.SAYIMLI,
        unit="adet",
        min_stock=10,
    )
    cone = Equipment(
        category_id=category.category_id,
        name="Huni",
        track_type=TrackType.SAYIMLI,
        unit="adet",
        min_stock=5,
    )
    person = Person(full_name="Zeynep Arslan", person_type=PersonType.SPORCU)
    facility = Facility(name="Saha Uyarı", facility_type="Futbol Sahası")
    db_session.add_all([ball, cone, person, facility])
    db_session.flush()
    mowing = MaintenancePlan(
        facility_id=facility.facility_id,
        maintenance_type=MaintenanceType.BICME,
        period_days=7,
        next_date=date(2026, 12, 10),
    )
    watering = MaintenancePlan(
        facility_id=facility.facility_id,
        maintenance_type=MaintenanceType.SULAMA,
        period_days=2,
        next_date=date(2026, 12, 10),
    )
    assignment = Assignment(
        equipment_id=ball.equipment_id,
        person_id=person.person_id,
        issued_by=user.user_id,
        quantity=1,
        issue_date=date(2026, 11, 1),
        due_date=date(2026, 12, 1),
    )
    db_session.add_all([mowing, watering, assignment])
    db_session.flush()
    return {
        "ball": ball.equipment_id,
        "cone": cone.equipment_id,
        "facility": facility.facility_id,
        "mowing": mowing.plan_id,
        "watering": watering.plan_id,
        "assignment": assignment.assignment_id,
    }


def alerts(session: Session, alert_type: AlertType) -> list[tuple[AlertStatus, int | None]]:
    rows = session.execute(
        select(Alert.status, Alert.equipment_id, Alert.plan_id, Alert.assignment_id)
        .where(Alert.alert_type == alert_type)
        .order_by(Alert.alert_id)
    ).all()
    return [(status, eq or plan or assignment) for status, eq, plan, assignment in rows]


def test_raise_creates_an_open_alert(db_session: Session, targets: dict[str, int]):
    with frozen_time(datetime(2026, 11, 3, 9, 15, tzinfo=UTC)):
        alert = raise_alert(
            db_session,
            DUSUK,
            "Futbol Topu stok seviyesi kritik (8/10).",
            equipment_id=targets["ball"],
        )

    assert alert is not None
    assert (alert.status, alert.equipment_id, alert.created_at) == (
        AlertStatus.ACIK,
        targets["ball"],
        datetime(2026, 11, 3, 9, 15),
    )
    assert alert.message == "Futbol Topu stok seviyesi kritik (8/10)."


def test_no_second_alert_while_one_is_open(db_session: Session, targets: dict[str, int]):
    first = raise_alert(db_session, DUSUK, "kritik (9/10)", equipment_id=targets["ball"])
    second = raise_alert(db_session, DUSUK, "kritik (8/10)", equipment_id=targets["ball"])

    assert first is not None
    assert second is None
    assert alerts(db_session, DUSUK) == [(AlertStatus.ACIK, targets["ball"])]


def test_read_alert_still_counts_as_open(db_session: Session, targets: dict[str, int]):
    first = raise_alert(db_session, DUSUK, "kritik", equipment_id=targets["ball"])
    first.status = AlertStatus.OKUNDU
    db_session.flush()

    assert raise_alert(db_session, DUSUK, "kritik", equipment_id=targets["ball"]) is None


def test_new_alert_after_resolution(db_session: Session, targets: dict[str, int]):
    raise_alert(db_session, DUSUK, "kritik", equipment_id=targets["ball"])
    resolved = resolve_alerts(db_session, DUSUK, equipment_id=targets["ball"])
    again = raise_alert(db_session, DUSUK, "kritik", equipment_id=targets["ball"])

    assert resolved == 1
    assert again is not None
    assert alerts(db_session, DUSUK) == [
        (AlertStatus.COZULDU, targets["ball"]),
        (AlertStatus.ACIK, targets["ball"]),
    ]


def test_duplicates_are_per_target(db_session: Session, targets: dict[str, int]):
    raise_alert(db_session, DUSUK, "Futbol Topu kritik", equipment_id=targets["ball"])
    other = raise_alert(db_session, DUSUK, "Huni kritik", equipment_id=targets["cone"])

    assert other is not None


def test_maintenance_alerts_are_per_plan(db_session: Session, targets: dict[str, int]):
    for plan in ("mowing", "watering"):
        created = raise_alert(
            db_session,
            YAKLASIYOR,
            "Bakım yaklaşıyor",
            facility_id=targets["facility"],
            plan_id=targets[plan],
        )
        assert created is not None

    assert len(alerts(db_session, YAKLASIYOR)) == 2


def test_resolve_several_types_for_one_plan(db_session: Session, targets: dict[str, int]):
    raise_alert(db_session, YAKLASIYOR, "yaklaşıyor", plan_id=targets["mowing"])
    raise_alert(db_session, GECIKTI, "gecikti", plan_id=targets["mowing"])
    raise_alert(db_session, YAKLASIYOR, "yaklaşıyor", plan_id=targets["watering"])

    resolved = resolve_alerts(db_session, [YAKLASIYOR, GECIKTI], plan_id=targets["mowing"])

    assert resolved == 2
    assert alerts(db_session, YAKLASIYOR) == [
        (AlertStatus.COZULDU, targets["mowing"]),
        (AlertStatus.ACIK, targets["watering"]),
    ]
    assert alerts(db_session, GECIKTI) == [(AlertStatus.COZULDU, targets["mowing"])]


def test_resolve_counts_only_open_alerts(db_session: Session, targets: dict[str, int]):
    raise_alert(
        db_session, AlertType.IADE_GECIKTI, "iade gecikti", assignment_id=targets["assignment"]
    )

    first = resolve_alerts(db_session, AlertType.IADE_GECIKTI, assignment_id=targets["assignment"])
    second = resolve_alerts(db_session, AlertType.IADE_GECIKTI, assignment_id=targets["assignment"])

    assert (first, second) == (1, 0)


@pytest.mark.parametrize(
    ("alert_type", "target"),
    [(DUSUK, "facility_id"), (AlertType.IADE_GECIKTI, "equipment_id"), (GECIKTI, "facility_id")],
)
def test_identifying_target_is_required(db_session: Session, alert_type: AlertType, target: str):
    with pytest.raises(ValueError, match="require"):
        raise_alert(db_session, alert_type, "mesaj", **{target: 1})


@pytest.mark.parametrize("message", ["", "   ", "x" * 501])
def test_message_must_have_1_to_500_characters(
    db_session: Session, targets: dict[str, int], message: str
):
    with pytest.raises(ValueError, match="message"):
        raise_alert(db_session, DUSUK, message, equipment_id=targets["ball"])


def test_resolve_without_target_is_refused(db_session: Session):
    with pytest.raises(ValueError, match="target"):
        resolve_alerts(db_session, DUSUK)


def test_raise_and_resolve_do_not_commit(migrated_engine: Engine):
    # A plain session with a real transaction: a commit inside the helpers would be visible.
    with Session(migrated_engine) as session:
        try:
            category = Category(category_name="Commit Testi")
            session.add(category)
            session.flush()
            equipment = Equipment(
                category_id=category.category_id,
                name="Top",
                track_type=TrackType.SAYIMLI,
                unit="adet",
                min_stock=1,
            )
            session.add(equipment)
            session.flush()
            alert = raise_alert(session, DUSUK, "kritik", equipment_id=equipment.equipment_id)
            resolve_alerts(session, DUSUK, equipment_id=equipment.equipment_id)
            with migrated_engine.connect() as other:
                visible = other.execute(
                    text("SELECT COUNT(*) FROM alerts WHERE alert_id = :id"),
                    {"id": alert.alert_id},
                ).scalar_one()
        finally:
            session.rollback()

    assert visible == 0
