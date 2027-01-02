import pytest
from sqlalchemy import select

from app.core.models import AuditLog, RoleName
from app.modules.assignments.models import AssignmentStatus, PersonType
from tests.factories import make_assignment, make_member, make_person


def test_depo_can_create_update_and_deactivate_person(depo_client):
    response = depo_client.post(
        "/api/v1/persons",
        json={
            "full_name": "Ayşe Yılmaz",
            "person_type": "PERSONEL",
            "team_unit": "Depo",
            "phone": "+90 (532) 111-22-33",
        },
    )
    assert response.status_code == 201
    person = response.json()
    assert person["person_type"] == PersonType.PERSONEL
    assert person["phone"] == "0532 111 22 33"

    updated = depo_client.patch(
        f"/api/v1/persons/{person['person_id']}",
        json={"team_unit": "Spor Okulu"},
    )
    assert updated.status_code == 200
    assert updated.json()["team_unit"] == "Spor Okulu"

    inactive = depo_client.patch(
        f"/api/v1/persons/{person['person_id']}/status", json={"is_active": False}
    )
    assert inactive.status_code == 200
    assert inactive.json()["is_active"] is False


def test_admin_can_read_and_filter_persons(yonetici_client, db_session):
    make_person(db_session, full_name="İpek Kaya", person_type=PersonType.SPORCU, team_unit="U19")
    make_person(
        db_session, full_name="Ahmet Demir", person_type=PersonType.PERSONEL, team_unit="Depo"
    )
    response = yonetici_client.get(
        "/api/v1/persons", params={"person_type": "SPORCU", "team_unit": "U19"}
    )
    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["full_name"] == "İpek Kaya"


def test_technical_personnel_cannot_manage_persons(teknik_client):
    response = teknik_client.post(
        "/api/v1/persons", json={"full_name": "Test Kişi", "person_type": "SPORCU"}
    )
    assert response.status_code == 403


@pytest.mark.parametrize(
    "text", ["0532 111", "532111", "+90 532 111 22 33", "905321112233", "22 33", "ayşe"]
)
def test_persons_are_found_by_name_or_phone(depo_client, db_session, text):
    make_person(db_session, full_name="Ayşe Yılmaz", phone="0532 111 22 33")
    make_person(db_session, full_name="Ahmet Demir", phone="0533 444 55 66")
    make_person(db_session, full_name="Telefonsuz Kişi", phone=None)

    found = depo_client.get("/api/v1/persons", params={"q": text}).json()

    assert [person["full_name"] for person in found["items"]] == ["Ayşe Yılmaz"]


def test_person_history_shows_the_open_exception(yonetici_client, db_session):
    assignment = make_assignment(db_session, status=AssignmentStatus.GECIKMIS)
    url = f"/api/v1/persons/{assignment.person_id}"

    before = yonetici_client.get(f"{url}/assignments").json()["person"]
    yonetici_client.post(f"{url}/assignment-exceptions", json={"reason": "Turnuva için"})
    after = yonetici_client.get(f"{url}/assignments").json()["person"]

    assert before["has_open_assignment_exception"] is False
    assert after["has_open_assignment_exception"] is True


@pytest.mark.parametrize("role", [RoleName.YONETICI, RoleName.DEPO_SORUMLUSU])
def test_editing_a_person_updates_the_phone_of_the_account(client_as, db_session, role):
    person = make_person(db_session, full_name="Elif Üye", phone="0532 111 22 33")
    member = make_member(db_session, person, full_name="Elif Üye", phone="0532 111 22 33")

    response = client_as(role).patch(
        f"/api/v1/persons/{person.person_id}", json={"phone": "05334445566"}
    )

    assert response.status_code == 200, response.text
    db_session.refresh(member)
    assert member.phone == "0533 444 55 66"
    # Depo Sorumlusu gets a member's number masked (#178).
    shown = "0533 *** ** 66" if role == RoleName.DEPO_SORUMLUSU else member.phone
    assert response.json()["phone"] == shown
    rows = db_session.scalars(select(AuditLog).where(AuditLog.action == "USER_UPDATED")).all()
    assert [row.entity_id for row in rows] == [member.user_id]


def test_yonetici_edits_but_does_not_create_or_deactivate_persons(yonetici_client, db_session):
    person = make_person(db_session)
    url = f"/api/v1/persons/{person.person_id}"

    assert yonetici_client.patch(url, json={"team_unit": "U19"}).status_code == 200
    assert yonetici_client.patch(f"{url}/status", json={"is_active": False}).status_code == 403
    assert yonetici_client.post("/api/v1/persons", json={}).status_code == 403


def test_teknik_and_members_cannot_edit_persons(teknik_client, client_as, db_session):
    member = make_member(db_session)
    url = f"/api/v1/persons/{member.person_id}"

    for client in (teknik_client, client_as(user=member)):
        assert client.patch(url, json={"phone": "0533 444 55 66"}).status_code == 403
