"""[P3-Hi1] #130 - multi-sport areas, support areas (changing room, shower, common area) and the
QR/turnstile option per area."""

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.models import AuditLog, RoleName
from app.modules.facilities.facilities.models import AreaType, Facility
from tests.clients import ApiClient
from tests.factories import make_facility

URL = "/api/v1/facilities"
SPORT_TYPES = ["HALI_SAHA", "BASKETBOL", "TENIS", "VOLEYBOL", "YUZME_HAVUZU", "FITNESS"]
SUPPORT_TYPES = ["SOYUNMA_ODASI", "DUS", "ORTAK_ALAN"]


def area(name: str, area_type: str, **extra) -> dict:
    return {"name": name, "facility_type": "Alan", "area_type": area_type, **extra}


def field_error(response, field: str) -> str:
    assert response.status_code == 400, response.text
    return response.json()["error"]["details"]["fields"][field]


# --- Area type ---------------------------------------------------------------------------------


@pytest.mark.parametrize("area_type", SPORT_TYPES)
def test_every_sport_area_type_can_be_created(yonetici_client: ApiClient, area_type: str):
    response = yonetici_client.post(URL, json=area(f"Alan {area_type}", area_type))

    assert response.status_code == 201, response.text
    body = response.json()
    assert (body["area_type"], body["parent_facility_id"], body["qr_enabled"]) == (
        area_type,
        None,
        False,
    )


def test_area_type_is_required_and_must_be_known(yonetici_client: ApiClient):
    missing = yonetici_client.post(URL, json={"name": "Türsüz", "facility_type": "Alan"})
    unknown = yonetici_client.post(URL, json=area("Bilinmeyen", "BUZ_PISTI"))

    assert field_error(missing, "area_type") == "Bu alan zorunludur."
    assert field_error(unknown, "area_type") == "Geçersiz seçim."


def test_area_type_cannot_be_cleared(yonetici_client: ApiClient, db_session: Session):
    field = make_facility(db_session)

    response = yonetici_client.patch(f"{URL}/{field.facility_id}", json={"area_type": None})

    assert field_error(response, "area_type") == "Bu alan boş olamaz."


# --- Support areas -----------------------------------------------------------------------------


@pytest.mark.parametrize("support_type", SUPPORT_TYPES)
def test_support_area_is_linked_to_a_sport_area(
    yonetici_client: ApiClient, db_session: Session, support_type: str
):
    pool = make_facility(db_session, name="Havuz", area_type=AreaType.YUZME_HAVUZU)

    response = yonetici_client.post(
        URL, json=area(f"Destek {support_type}", support_type, parent_facility_id=pool.facility_id)
    )

    assert response.status_code == 201, response.text
    assert response.json()["parent_facility_id"] == pool.facility_id


def test_support_area_without_sport_area_is_rejected(yonetici_client: ApiClient):
    response = yonetici_client.post(URL, json=area("Soyunma 1", "SOYUNMA_ODASI"))

    assert field_error(response, "parent_facility_id") == (
        "Destek alanı bir spor alanına bağlanmalıdır."
    )


def test_changing_room_cannot_be_linked_to_another_support_area(
    yonetici_client: ApiClient, db_session: Session
):
    """Acceptance criterion of #130."""
    field = make_facility(db_session, area_type=AreaType.HALI_SAHA)
    shower = make_facility(db_session, area_type=AreaType.DUS, parent_facility_id=field.facility_id)

    response = yonetici_client.post(
        URL, json=area("Soyunma 2", "SOYUNMA_ODASI", parent_facility_id=shower.facility_id)
    )

    assert "başka bir destek alanına bağlanamaz" in field_error(response, "parent_facility_id")
    assert db_session.scalar(select(Facility).where(Facility.name == "Soyunma 2")) is None


def test_sport_area_cannot_have_a_parent(yonetici_client: ApiClient, db_session: Session):
    field = make_facility(db_session)

    response = yonetici_client.post(
        URL, json=area("Kort 2", "TENIS", parent_facility_id=field.facility_id)
    )

    assert field_error(response, "parent_facility_id") == "Spor alanı başka bir alana bağlanamaz."


def test_unknown_parent_is_rejected(yonetici_client: ApiClient):
    response = yonetici_client.post(URL, json=area("Duş 9", "DUS", parent_facility_id=999_999))

    assert field_error(response, "parent_facility_id") == "Bağlanacak spor alanı bulunamadı."


def test_support_area_cannot_be_linked_to_itself(yonetici_client: ApiClient, db_session: Session):
    field = make_facility(db_session)
    room = make_facility(
        db_session, area_type=AreaType.SOYUNMA_ODASI, parent_facility_id=field.facility_id
    )

    response = yonetici_client.patch(
        f"{URL}/{room.facility_id}", json={"parent_facility_id": room.facility_id}
    )

    assert field_error(response, "parent_facility_id") == "Alan kendisine bağlanamaz."


def test_support_area_moves_to_another_sport_area(yonetici_client: ApiClient, db_session: Session):
    first = make_facility(db_session, area_type=AreaType.HALI_SAHA)
    second = make_facility(db_session, area_type=AreaType.BASKETBOL)
    room = make_facility(
        db_session, area_type=AreaType.SOYUNMA_ODASI, parent_facility_id=first.facility_id
    )

    response = yonetici_client.patch(
        f"{URL}/{room.facility_id}", json={"parent_facility_id": second.facility_id}
    )

    assert response.status_code == 200
    assert response.json()["parent_facility_id"] == second.facility_id
    [entry] = list(
        db_session.scalars(
            select(AuditLog).where(
                AuditLog.action == "FACILITY_UPDATED", AuditLog.entity_id == room.facility_id
            )
        )
    )
    assert entry.details == {
        "parent_facility_id": {"old": first.facility_id, "new": second.facility_id}
    }


def test_support_area_cannot_lose_its_sport_area(yonetici_client: ApiClient, db_session: Session):
    field = make_facility(db_session)
    room = make_facility(
        db_session, area_type=AreaType.SOYUNMA_ODASI, parent_facility_id=field.facility_id
    )

    response = yonetici_client.patch(f"{URL}/{room.facility_id}", json={"parent_facility_id": None})

    assert field_error(response, "parent_facility_id") == (
        "Destek alanı bir spor alanına bağlanmalıdır."
    )


def test_sport_area_with_support_areas_cannot_become_a_support_area(
    yonetici_client: ApiClient, db_session: Session
):
    field = make_facility(db_session)
    other = make_facility(db_session)
    make_facility(db_session, area_type=AreaType.DUS, parent_facility_id=field.facility_id)

    response = yonetici_client.patch(
        f"{URL}/{field.facility_id}",
        json={"area_type": "ORTAK_ALAN", "parent_facility_id": other.facility_id},
    )

    assert "destek alanı türüne çevrilemez" in field_error(response, "area_type")
    assert db_session.get(Facility, field.facility_id).area_type == AreaType.HALI_SAHA


def test_sport_area_changes_to_another_sport_type_and_keeps_support_areas(
    yonetici_client: ApiClient, db_session: Session
):
    hall = make_facility(db_session, area_type=AreaType.BASKETBOL)
    make_facility(db_session, area_type=AreaType.DUS, parent_facility_id=hall.facility_id)

    response = yonetici_client.patch(f"{URL}/{hall.facility_id}", json={"area_type": "VOLEYBOL"})

    assert response.status_code == 200
    assert response.json()["area_type"] == "VOLEYBOL"


def test_support_area_becomes_a_sport_area_when_its_link_is_cleared(
    yonetici_client: ApiClient, db_session: Session
):
    field = make_facility(db_session)
    room = make_facility(
        db_session, area_type=AreaType.ORTAK_ALAN, parent_facility_id=field.facility_id
    )
    url = f"{URL}/{room.facility_id}"

    keeps_parent = yonetici_client.patch(url, json={"area_type": "FITNESS"})
    cleared = yonetici_client.patch(url, json={"area_type": "FITNESS", "parent_facility_id": None})

    assert (
        field_error(keeps_parent, "parent_facility_id") == "Spor alanı başka bir alana bağlanamaz."
    )
    assert cleared.status_code == 200
    assert (cleared.json()["area_type"], cleared.json()["parent_facility_id"]) == ("FITNESS", None)


def test_older_areas_can_still_be_edited_without_touching_the_link(
    yonetici_client: ApiClient, db_session: Session
):
    """Backward compatibility: a backfilled changing room without a parent (F0 migration) can
    still get its other fields edited; the link is checked only when it changes."""
    room = make_facility(db_session, area_type=AreaType.SOYUNMA_ODASI)

    response = yonetici_client.patch(f"{URL}/{room.facility_id}", json={"capacity": 12})

    assert response.status_code == 200


# --- QR / turnstile option ---------------------------------------------------------------------


def test_qr_option_is_set_on_create_and_edit(yonetici_client: ApiClient, db_session: Session):
    created = yonetici_client.post(URL, json=area("QR Kort", "TENIS", qr_enabled=True))
    assert created.status_code == 201
    facility_id = created.json()["facility_id"]
    assert created.json()["qr_enabled"] is True

    off = yonetici_client.patch(f"{URL}/{facility_id}", json={"qr_enabled": False})
    cleared = yonetici_client.patch(f"{URL}/{facility_id}", json={"qr_enabled": None})

    assert off.json()["qr_enabled"] is False
    assert field_error(cleared, "qr_enabled") == "Bu alan boş olamaz."
    assert db_session.get(Facility, facility_id).qr_enabled is False


@pytest.mark.parametrize("role", [RoleName.DEPO_SORUMLUSU, RoleName.TEKNIK_PERSONEL])
def test_only_yonetici_defines_areas_and_their_qr_option(client_as, role, db_session: Session):
    """BR-17 stays: Depo and Teknik cannot create areas or switch QR entry."""
    other = client_as(role)
    field = make_facility(db_session)

    assert other.post(URL, json=area("Rol Alanı", "TENIS", qr_enabled=True)).status_code == 403
    assert other.patch(f"{URL}/{field.facility_id}", json={"qr_enabled": True}).status_code == 403


def test_create_audit_records_area_fields(yonetici_client: ApiClient, db_session: Session):
    field = make_facility(db_session)

    response = yonetici_client.post(
        URL, json=area("Duş A", "DUS", parent_facility_id=field.facility_id, qr_enabled=False)
    )

    [entry] = list(
        db_session.scalars(
            select(AuditLog).where(
                AuditLog.action == "FACILITY_CREATED",
                AuditLog.entity_id == response.json()["facility_id"],
            )
        )
    )
    assert entry.details["area_type"] == "DUS"
    assert entry.details["parent_facility_id"] == field.facility_id
    assert entry.details["qr_enabled"] is False


# --- Detail and list ---------------------------------------------------------------------------


def test_detail_lists_support_areas_and_names_the_sport_area(
    teknik_client: ApiClient, db_session: Session
):
    pool = make_facility(db_session, name="Olimpik Havuz", area_type=AreaType.YUZME_HAVUZU)
    showers = make_facility(
        db_session,
        name="Havuz Duşları",
        area_type=AreaType.DUS,
        parent_facility_id=pool.facility_id,
    )
    room = make_facility(
        db_session,
        name="Havuz Soyunma Odası",
        area_type=AreaType.SOYUNMA_ODASI,
        parent_facility_id=pool.facility_id,
    )

    pool_body = teknik_client.get(f"{URL}/{pool.facility_id}").json()
    room_body = teknik_client.get(f"{URL}/{room.facility_id}").json()

    assert pool_body["area_type"] == "YUZME_HAVUZU"
    assert pool_body["parent_facility_name"] is None
    assert [
        (s["facility_id"], s["name"], s["area_type"], s["status"])
        for s in pool_body["support_areas"]
    ] == [
        (showers.facility_id, "Havuz Duşları", "DUS", "ACIK"),
        (room.facility_id, "Havuz Soyunma Odası", "SOYUNMA_ODASI", "ACIK"),
    ]
    assert room_body["parent_facility_id"] == pool.facility_id
    assert room_body["parent_facility_name"] == "Olimpik Havuz"
    assert room_body["support_areas"] == []


def test_list_filters_by_area_type_and_area_group(depo_client: ApiClient, db_session: Session):
    court = make_facility(db_session, name="Filtre Kort", area_type=AreaType.TENIS)
    make_facility(db_session, name="Filtre Salon", area_type=AreaType.BASKETBOL)
    make_facility(
        db_session,
        name="Filtre Soyunma",
        area_type=AreaType.SOYUNMA_ODASI,
        parent_facility_id=court.facility_id,
    )

    def names(**params) -> list[str]:
        response = depo_client.get(URL, params={"q": "Filtre", **params})
        assert response.status_code == 200, response.text
        return sorted(item["name"] for item in response.json()["items"])

    assert names(area_type="TENIS") == ["Filtre Kort"]
    assert names(area_group="SPOR") == ["Filtre Kort", "Filtre Salon"]
    assert names(area_group="DESTEK") == ["Filtre Soyunma"]
    assert depo_client.get(URL, params={"area_group": "BASKA"}).status_code == 400
    assert depo_client.get(URL, params={"area_type": "BUZ"}).status_code == 400


def test_list_items_carry_area_fields(depo_client: ApiClient, db_session: Session):
    make_facility(db_session, name="Alan Alanları", area_type=AreaType.FITNESS, qr_enabled=True)

    [item] = depo_client.get(URL, params={"q": "Alan Alanları"}).json()["items"]

    assert (item["area_type"], item["parent_facility_id"], item["qr_enabled"]) == (
        "FITNESS",
        None,
        True,
    )


def test_qr_is_only_for_sport_areas(yonetici_client, db_session):
    message = "QR girişi yalnızca spor alanlarında açılabilir."
    court = make_facility(db_session, area_type=AreaType.TENIS, qr_enabled=True)
    parent = {"parent_facility_id": court.facility_id}

    refused = yonetici_client.post(URL, json=area("Soyunma QR", "DUS", qr_enabled=True, **parent))
    assert field_error(refused, "qr_enabled") == message
    room = yonetici_client.post(URL, json=area("Soyunma", "DUS", **parent)).json()
    enabled = yonetici_client.patch(f"{URL}/{room['facility_id']}", json={"qr_enabled": True})
    assert field_error(enabled, "qr_enabled") == message
    other = make_facility(db_session, area_type=AreaType.TENIS, qr_enabled=True)
    changed = {"area_type": "DUS", **parent}
    turned = yonetici_client.patch(f"{URL}/{other.facility_id}", json=changed)
    assert field_error(turned, "qr_enabled") == message
    off = yonetici_client.patch(f"{URL}/{other.facility_id}", json={**changed, "qr_enabled": False})
    assert off.status_code == 200, off.text
