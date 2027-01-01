"""P3-H2 (#122): a phone is required for persons and for every zimmet."""

import pytest
from sqlalchemy import select

from app.core.models import RoleName
from app.modules.assignments.models import Assignment
from tests.factories import make_assignment, make_equipment, make_person, make_user

PERSONS = "/api/v1/persons"


@pytest.mark.parametrize("phone", [None, "", "12345"])
def test_a_person_needs_a_valid_phone(depo_client, phone):
    body = {"full_name": "Ece Yurt", "person_type": "SPORCU", "phone": phone}
    missing = {"full_name": "Ece Yurt", "person_type": "SPORCU"}

    for sent in (body, missing):
        response = depo_client.post(PERSONS, json=sent)
        assert response.status_code == 400
        assert "phone" in response.json()["error"]["details"]["fields"]


def test_an_old_record_without_a_phone_gets_it_with_its_next_edit(depo_client, db_session):
    person = make_person(db_session, phone=None, team_unit="U17")
    path = f"{PERSONS}/{person.person_id}"

    refused = depo_client.patch(path, json={"team_unit": "U19"})
    assert refused.status_code == 400
    assert "phone" in refused.json()["error"]["details"]["fields"]

    saved = depo_client.patch(path, json={"team_unit": "U19", "phone": "5321112233"})
    assert (saved.status_code, saved.json()["phone"]) == (200, "0532 111 22 33")
    assert depo_client.patch(path, json={"team_unit": "U21"}).status_code == 200
    assert depo_client.patch(path, json={"phone": ""}).status_code == 400


def test_no_zimmet_without_a_phone(depo_client, db_session):
    person, equipment = make_person(db_session, phone=None), make_equipment(db_session)

    response = depo_client.post(
        "/api/v1/assignments",
        json={
            "person_id": person.person_id,
            "equipment_id": equipment.equipment_id,
            "quantity": 1,
        },
    )

    assert response.status_code == 409
    assert response.json()["error"]["message"] == (
        "Telefon numarası kayıtlı olmayan kişiye zimmet yapılamaz."
    )
    assert db_session.scalars(select(Assignment)).all() == []


def test_zimmet_detail_shows_both_phones(yonetici_client, db_session):
    person = make_person(db_session, phone="0532 111 22 33")
    depo = make_user(db_session, RoleName.DEPO_SORUMLUSU, phone="0533 444 55 66")
    assignment = make_assignment(db_session, person=person, issued_by=depo)

    detail = yonetici_client.get(f"/api/v1/assignments/{assignment.assignment_id}").json()
    (history,) = yonetici_client.get(f"{PERSONS}/{person.person_id}/assignments").json()[
        "assignments"
    ]

    for shown in (detail, history):
        assert shown["person"]["phone"] == "0532 111 22 33"
        assert shown["issued_by"]["phone"] == "0533 444 55 66"
