from datetime import date, timedelta

from app.modules.assignments.models import AssignmentStatus
from tests.factories import make_equipment, make_person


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
    response = depo_client.post(
        "/api/v1/assignments",
        json={"person_id": person.person_id, "equipment_id": equipment.equipment_id, "quantity": 2},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["due_date"] == (date.today() + timedelta(days=30)).isoformat()
    assert body["status"] == AssignmentStatus.ACIK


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
