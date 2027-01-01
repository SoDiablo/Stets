from app.modules.assignments.models import PersonType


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
    from tests.factories import make_person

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
