from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select

from app.core import alerts
from app.core.models import Alert, AlertStatus, AlertType, AuditLog, RoleName
from app.core.time import frozen_time, today_local
from app.modules.assignments import service
from app.modules.assignments.jobs import mark_overdue
from app.modules.assignments.models import AssignmentStatus, ReturnCondition
from app.modules.assignments.schemas import AssignmentReturnCreate
from tests.factories import (
    make_assignment,
    make_equipment,
    make_fault_report,
    make_person,
    make_user,
)

# The CI runner's clock is UTC; from 21:00 UTC the Istanbul date (the app's "today") is one day
# ahead, so date.today() must not be used for expected dates in these tests.
NEXT_DAY_IN_ISTANBUL = datetime(2026, 12, 13, 21, 30, tzinfo=UTC)


def _inventory_stubs(monkeypatch):
    from app.modules.inventory import service

    monkeypatch.setattr(
        service, "assert_assignable", lambda session, equipment_id, qty: None, raising=False
    )
    monkeypatch.setattr(
        service,
        "issue_for_assignment",
        lambda session, equipment_id, qty, user_id, assignment_id: None,
        raising=False,
    )


def test_assignment_defaults_due_date_and_calls_inventory(depo_client, db_session, monkeypatch):
    _inventory_stubs(monkeypatch)
    person = make_person(db_session)
    equipment = make_equipment(db_session)
    # 21:30 UTC is already the next day in Istanbul; "today" is the Istanbul date (today_local).
    with frozen_time(NEXT_DAY_IN_ISTANBUL):
        today = today_local()
        response = depo_client.post(
            "/api/v1/assignments",
            json={
                "person_id": person.person_id,
                "equipment_id": equipment.equipment_id,
                "quantity": 2,
            },
        )
    assert today == date(2026, 12, 14)
    assert response.status_code == 201
    body = response.json()
    assert body["due_date"] == (today + timedelta(days=30)).isoformat()
    assert body["status"] == AssignmentStatus.ACIK


def test_br09_manager_exception_is_one_use_and_audited(
    depo_client, yonetici_client, db_session, monkeypatch
):
    _inventory_stubs(monkeypatch)
    person = make_person(db_session)
    overdue_equipment = make_equipment(db_session)
    next_equipment = make_equipment(db_session, name="İkinci Ekipman")
    make_assignment(
        db_session,
        person=person,
        equipment=overdue_equipment,
        issued_by=depo_client.user,
        issue_date=date.today() - timedelta(days=10),
        due_date=date.today() - timedelta(days=1),
    )
    mark_overdue(db_session)
    db_session.commit()

    refused = depo_client.post(
        "/api/v1/assignments",
        json={
            "person_id": person.person_id,
            "equipment_id": next_equipment.equipment_id,
            "quantity": 1,
        },
    )
    assert refused.status_code == 409
    assert refused.json()["error"]["rule"] == "BR-09"

    granted = yonetici_client.post(
        f"/api/v1/persons/{person.person_id}/assignment-exceptions",
        json={"reason": "Client-approved exception"},
    )
    assert granted.status_code == 200
    assert granted.json()["has_open_assignment_exception"] is True
    audit_row = db_session.scalar(
        select(AuditLog).where(AuditLog.action == "ASSIGNMENT_EXCEPTION_GRANTED")
    )
    assert audit_row is not None

    created = yonetici_client.post(
        "/api/v1/assignments",
        json={
            "person_id": person.person_id,
            "equipment_id": next_equipment.equipment_id,
            "quantity": 1,
        },
    )
    assert created.status_code == 201
    second = yonetici_client.post(
        "/api/v1/assignments",
        json={
            "person_id": person.person_id,
            "equipment_id": next_equipment.equipment_id,
            "quantity": 1,
        },
    )
    assert second.status_code == 409
    assert second.json()["error"]["rule"] == "BR-09"


def test_br09_a_new_grant_after_a_used_one_allows_exactly_one_more_assignment(
    depo_client, yonetici_client, db_session, monkeypatch
):
    """#144: the second grant answered 200, but the next assignment still got 409."""
    _inventory_stubs(monkeypatch)
    person = make_person(db_session)
    overdue = make_assignment(
        db_session,
        person=person,
        issued_by=depo_client.user,
        issue_date=today_local() - timedelta(days=10),
        due_date=today_local() - timedelta(days=1),
    )
    equipment = make_equipment(db_session, name="İkinci Ekipman")
    mark_overdue(db_session)
    db_session.commit()

    def grant(reason: str):
        return yonetici_client.post(
            f"/api/v1/persons/{person.person_id}/assignment-exceptions", json={"reason": reason}
        )

    def assign():
        return yonetici_client.post(
            "/api/v1/assignments",
            json={
                "person_id": person.person_id,
                "equipment_id": equipment.equipment_id,
                "quantity": 1,
            },
        )

    reasons = ["Birinci istisna", "İkinci istisna"]
    for reason in reasons:
        assert grant(reason).status_code == 200
        assert grant("Açık istisna varken").status_code == 409  # one open exception at a time
        assert assign().status_code == 201
        refused = assign()
        assert refused.status_code == 409
        assert refused.json()["error"]["rule"] == "BR-09"

    granted = db_session.scalars(
        select(AuditLog)
        .where(AuditLog.action == "ASSIGNMENT_EXCEPTION_GRANTED")
        .order_by(AuditLog.audit_id)
    ).all()
    assert [(row.entity_id, row.details["reason"]) for row in granted] == [
        (overdue.assignment_id, reason) for reason in reasons
    ]


def test_assignment_exception_requires_manager_and_reason(
    depo_client, teknik_client, yonetici_client, db_session
):
    person = make_person(db_session)
    overdue_equipment = make_equipment(db_session)
    make_assignment(
        db_session,
        person=person,
        equipment=overdue_equipment,
        issued_by=depo_client.user,
        issue_date=date.today() - timedelta(days=10),
        due_date=date.today() - timedelta(days=1),
    )
    mark_overdue(db_session)
    db_session.commit()

    missing_reason = yonetici_client.post(
        f"/api/v1/persons/{person.person_id}/assignment-exceptions", json={}
    )
    assert missing_reason.status_code == 400
    forbidden = depo_client.post(
        f"/api/v1/persons/{person.person_id}/assignment-exceptions",
        json={"reason": "not allowed"},
    )
    assert forbidden.status_code == 403
    technical = teknik_client.post(
        f"/api/v1/persons/{person.person_id}/assignment-exceptions",
        json={"reason": "not allowed"},
    )
    assert technical.status_code == 403


def test_assignment_rejects_due_date_before_issue(depo_client, db_session, monkeypatch):
    _inventory_stubs(monkeypatch)
    person = make_person(db_session)
    equipment = make_equipment(db_session)
    response = depo_client.post(
        "/api/v1/assignments",
        json={
            "person_id": person.person_id,
            "equipment_id": equipment.equipment_id,
            "quantity": 1,
            "issue_date": "2026-12-10",
            "due_date": "2026-12-09",
        },
    )
    assert response.status_code == 409
    assert response.json()["error"]["rule"] == "BR-06"


def test_mixed_returns_close_assignment_and_delegate_to_providers(db_session, monkeypatch):
    from app.modules.facilities.faults import service as faults_service
    from app.modules.inventory import service as inventory_service

    calls = []
    monkeypatch.setattr(
        inventory_service,
        "receive_return",
        lambda session, equipment_id, qty, user_id, assignment_id: calls.append(("stock", qty)),
        raising=False,
    )
    monkeypatch.setattr(
        faults_service,
        "create_fault_from_return",
        lambda session, equipment_id, qty, assignment_id, reported_by, description, severity: (
            calls.append(("fault", qty, description, severity)) or fault.fault_id
        ),
        raising=False,
    )
    actor = make_user(db_session, RoleName.DEPO_SORUMLUSU)
    assignment = make_assignment(db_session, quantity=5, issued_by=actor)
    fault = make_fault_report(db_session, reported_by=actor, equipment_id=assignment.equipment_id)

    service.create_return(
        db_session,
        actor,
        assignment.assignment_id,
        AssignmentReturnCreate(quantity=3, return_condition=ReturnCondition.SAGLAM),
    )
    service.create_return(
        db_session,
        actor,
        assignment.assignment_id,
        AssignmentReturnCreate(
            quantity=1,
            return_condition=ReturnCondition.HASARLI,
            fault_description="Kırık",
            severity="YUKSEK",
        ),
    )
    updated, item, fault_id = service.create_return(
        db_session,
        actor,
        assignment.assignment_id,
        AssignmentReturnCreate(quantity=1, return_condition=ReturnCondition.KAYIP),
    )
    assert updated.status == AssignmentStatus.KAPANDI
    assert updated.returned_qty == 5
    assert item.return_condition == ReturnCondition.KAYIP
    assert fault_id is None
    assert calls == [("stock", 3), ("fault", 1, "Kırık", "YUKSEK")]


def test_return_cannot_exceed_open_quantity(db_session, monkeypatch):
    actor = make_user(db_session, RoleName.DEPO_SORUMLUSU)
    assignment = make_assignment(db_session, quantity=2, issued_by=actor)
    from app.modules.inventory import service as inventory_service

    monkeypatch.setattr(inventory_service, "receive_return", lambda *args: None, raising=False)
    try:
        service.create_return(
            db_session,
            actor,
            assignment.assignment_id,
            AssignmentReturnCreate(quantity=3, return_condition=ReturnCondition.SAGLAM),
        )
    except Exception as error:
        assert getattr(error, "rule", None) == "BR-07"
    else:
        raise AssertionError("expected BR-07")


def test_person_name_cannot_be_only_whitespace(depo_client):
    response = depo_client.post(
        "/api/v1/persons",
        json={"full_name": "   ", "person_type": "SPORCU"},
    )
    assert response.status_code == 400
    assert "full_name" in response.json()["error"]["details"]["fields"]


def test_return_date_must_be_between_issue_date_and_today(db_session, monkeypatch):
    # 21:30 UTC is already the next day in Istanbul; "today" is the Istanbul date (today_local).
    with frozen_time(NEXT_DAY_IN_ISTANBUL):
        today = today_local()
        actor = make_user(db_session, RoleName.DEPO_SORUMLUSU)
        assignment = make_assignment(
            db_session, issued_by=actor, issue_date=today - timedelta(days=2)
        )
        from app.modules.inventory import service as inventory_service

        monkeypatch.setattr(inventory_service, "receive_return", lambda *args: None, raising=False)
        for return_date in (
            assignment.issue_date - timedelta(days=1),
            today + timedelta(days=1),
        ):
            try:
                service.create_return(
                    db_session,
                    actor,
                    assignment.assignment_id,
                    AssignmentReturnCreate(
                        quantity=1,
                        return_condition=ReturnCondition.SAGLAM,
                        return_date=return_date,
                    ),
                )
            except Exception as error:
                assert getattr(error, "rule", None) == "BR-08"
            else:
                raise AssertionError("expected BR-08")


def test_assignment_list_uses_contract_shape_and_filters(depo_client, db_session):
    person = make_person(db_session)
    equipment = make_equipment(db_session)
    assignment = make_assignment(db_session, person=person, equipment=equipment, quantity=4)
    response = depo_client.get("/api/v1/assignments", params={"person_id": assignment.person_id})
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    item = body["items"][0]
    assert item["person"]["full_name"] == person.full_name
    assert item["equipment"]["name"] == equipment.name
    assert item["issued_by"]["user_id"] == assignment.issued_by
    assert item["open_qty"] == 4
    assert item["is_overdue"] is False

    empty = depo_client.get("/api/v1/assignments", params={"person_id": 999999})
    assert empty.status_code == 200
    assert empty.json()["total"] == 0


def test_assignment_detail_includes_returns(depo_client, db_session):
    assignment = make_assignment(db_session)
    response = depo_client.get(f"/api/v1/assignments/{assignment.assignment_id}")
    assert response.status_code == 200
    body = response.json()
    assert body["assignment_id"] == assignment.assignment_id
    assert body["person"]["person_id"] == assignment.person_id
    assert body["equipment"]["equipment_id"] == assignment.equipment_id
    assert body["returns"] == []


def test_mark_overdue_uses_istanbul_date_and_is_idempotent(db_session):
    actor = make_user(db_session, RoleName.DEPO_SORUMLUSU)
    assignment = make_assignment(
        db_session,
        issued_by=actor,
        issue_date=date(2026, 12, 10),
        due_date=date(2026, 12, 11),
    )
    with frozen_time(datetime(2026, 12, 11, 20, 59, tzinfo=UTC)):
        assert mark_overdue(db_session) == 0
        with frozen_time(datetime(2026, 12, 11, 21, 5, tzinfo=UTC)):
            assert mark_overdue(db_session) == 1
            assert mark_overdue(db_session) == 0
    db_session.refresh(assignment)
    assert assignment.status.value == "GECIKMIS"
    alerts = (
        db_session.query(Alert)
        .filter(
            Alert.alert_type == AlertType.IADE_GECIKTI,
            Alert.assignment_id == assignment.assignment_id,
            Alert.status.in_((AlertStatus.ACIK, AlertStatus.OKUNDU)),
        )
        .all()
    )
    assert len(alerts) == 1


def test_closed_past_due_assignment_is_not_marked_or_listed_as_overdue(depo_client, db_session):
    assignment = make_assignment(
        db_session,
        issue_date=date(2026, 12, 1),
        due_date=date(2026, 12, 2),
        status=AssignmentStatus.KAPANDI,
    )
    with frozen_time(datetime(2026, 12, 10, 12, tzinfo=UTC)):
        assert mark_overdue(db_session) == 0
        response = depo_client.get("/api/v1/assignments", params={"overdue_only": True})
    assert response.status_code == 200
    assert all(
        item["assignment_id"] != assignment.assignment_id for item in response.json()["items"]
    )


def test_full_return_of_overdue_assignment_resolves_alert(db_session, monkeypatch):
    from app.modules.inventory import service as inventory_service

    actor = make_user(db_session, RoleName.DEPO_SORUMLUSU)
    assignment = make_assignment(
        db_session,
        issued_by=actor,
        quantity=1,
        status=AssignmentStatus.GECIKMIS,
        issue_date=date(2026, 12, 1),
        due_date=date(2026, 12, 2),
    )
    alert = alerts.raise_alert(
        db_session,
        AlertType.IADE_GECIKTI,
        "İade gecikti: 8 gün.",
        assignment_id=assignment.assignment_id,
    )
    monkeypatch.setattr(inventory_service, "receive_return", lambda *args: None, raising=False)
    with frozen_time(datetime(2026, 12, 10, 12, tzinfo=UTC)):
        updated, _, _ = service.create_return(
            db_session,
            actor,
            assignment.assignment_id,
            AssignmentReturnCreate(quantity=1, return_condition=ReturnCondition.SAGLAM),
        )
    assert updated.status == AssignmentStatus.KAPANDI
    db_session.refresh(alert)
    assert alert.status == AlertStatus.COZULDU


def test_stats_counts_only_gecikmis_assignments(db_session):
    make_assignment(db_session, status=AssignmentStatus.GECIKMIS)
    make_assignment(db_session, status=AssignmentStatus.GECIKMIS)
    make_assignment(db_session, status=AssignmentStatus.ACIK)
    assert service.stats(db_session)["overdue_assignments"] == 2


def test_person_assignment_history_is_newest_first_with_returns(depo_client, db_session):
    person = make_person(db_session)
    older = make_assignment(
        db_session, person=person, issue_date=date(2026, 12, 1), status=AssignmentStatus.KAPANDI
    )
    newer = make_assignment(
        db_session, person=person, issue_date=date(2026, 12, 10), status=AssignmentStatus.GECIKMIS
    )
    from tests.factories import make_assignment_return

    make_assignment_return(db_session, assignment=older)
    response = depo_client.get(f"/api/v1/persons/{person.person_id}/assignments")
    assert response.status_code == 200
    body = response.json()
    assert body["person"]["person_id"] == person.person_id
    assert [item["assignment_id"] for item in body["assignments"]] == [
        newer.assignment_id,
        older.assignment_id,
    ]
    assert body["assignments"][0]["status"] == AssignmentStatus.GECIKMIS
    assert body["assignments"][1]["status"] == AssignmentStatus.KAPANDI
    assert len(body["assignments"][1]["returns"]) == 1


def test_person_assignment_history_unknown_person_is_404(depo_client):
    response = depo_client.get("/api/v1/persons/999999/assignments")
    assert response.status_code == 404
    assert response.json()["error"]["message"] == "Kişi bulunamadı."


def test_person_assignment_history_requires_assignment_read_role(teknik_client, db_session):
    person = make_person(db_session)
    response = teknik_client.get(f"/api/v1/persons/{person.person_id}/assignments")
    assert response.status_code == 403
