"""[P3-Hi2] #131 - maintenance and hygiene types per area type (mapping approved by Kusai).

Acceptance criterion: "Alan türüne uymayan bakım türü reddedilir." Older plans keep their type
and keep working (no data migration), the due alerts and BR-12 work with the new types.
"""

from datetime import timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.models import Alert, AlertType
from app.core.time import today_local
from app.modules.facilities.facilities.models import AreaType
from app.modules.facilities.jobs import check_maintenance_due
from app.modules.facilities.maintenance import service
from app.modules.facilities.maintenance.models import MaintenanceType
from tests.clients import ApiClient
from tests.factories import make_equipment, make_facility, make_maintenance_plan

PLANS = "/api/v1/maintenance-plans"
RECORDS = "/api/v1/maintenance-records"
T = MaintenanceType

APPROVED = {
    AreaType.HALI_SAHA: [T.BICME, T.HAVALANDIRMA, T.GUBRELEME, T.SULAMA, T.CIM_EKIMI, T.ILACLAMA],
    AreaType.TENIS: [T.ZEMIN_TEMIZLIGI, T.CIZGI_ZEMIN_BOYAMA, T.FILE_KONTROLU],
    AreaType.BASKETBOL: [T.ZEMIN_TEMIZLIGI, T.CIZGI_ZEMIN_BOYAMA, T.POTA_KONTROLU],
    AreaType.VOLEYBOL: [T.ZEMIN_TEMIZLIGI, T.CIZGI_ZEMIN_BOYAMA, T.FILE_KONTROLU],
    AreaType.YUZME_HAVUZU: [T.SU_ANALIZI, T.FILTRE_TEMIZLIGI, T.HIJYEN_DEZENFEKSIYON],
    AreaType.FITNESS: [T.CIHAZ_BAKIMI, T.HIJYEN_DEZENFEKSIYON],
    AreaType.SOYUNMA_ODASI: [T.HIJYEN_DEZENFEKSIYON, T.TESISAT_KONTROLU],
    AreaType.DUS: [T.HIJYEN_DEZENFEKSIYON, T.TESISAT_KONTROLU],
    AreaType.ORTAK_ALAN: [T.HIJYEN_DEZENFEKSIYON, T.TESISAT_KONTROLU],
}
LABELS = {
    T.ZEMIN_TEMIZLIGI: "Zemin Temizliği",
    T.CIZGI_ZEMIN_BOYAMA: "Çizgi / Zemin Boyama",
    T.FILE_KONTROLU: "File Kontrolü",
    T.POTA_KONTROLU: "Pota Kontrolü",
    T.SU_ANALIZI: "Su Analizi (Klor / pH)",
    T.FILTRE_TEMIZLIGI: "Filtre Temizliği",
    T.HIJYEN_DEZENFEKSIYON: "Hijyen / Dezenfeksiyon",
    T.CIHAZ_BAKIMI: "Cihaz Bakımı",
    T.TESISAT_KONTROLU: "Tesisat Kontrolü",
}


def area(session: Session, area_type: AreaType):
    """A facility of that type; a support area is linked to a sport area (#130 rule)."""
    if area_type in (AreaType.SOYUNMA_ODASI, AreaType.DUS, AreaType.ORTAK_ALAN):
        sport = make_facility(session, area_type=AreaType.YUZME_HAVUZU)
        return make_facility(session, area_type=area_type, parent_facility_id=sport.facility_id)
    return make_facility(session, area_type=area_type)


def plan_body(facility_id: int, maintenance_type: str) -> dict:
    return {
        "facility_id": facility_id,
        "maintenance_type": maintenance_type,
        "period_days": 30,
        "next_date": (today_local() + timedelta(days=30)).isoformat(),
    }


def record_body(facility_id: int, maintenance_type: str, **extra) -> dict:
    return {
        "facility_id": facility_id,
        "maintenance_type": maintenance_type,
        "maintenance_date": today_local().isoformat(),
        **extra,
    }


# --- The mapping ----------------------------------------------------------------------------


def test_the_mapping_is_the_approved_one():
    assert {
        kind: list(types) for kind, types in service.MAINTENANCE_TYPES_BY_AREA.items()
    } == APPROVED
    assert set(service.MAINTENANCE_TYPES_BY_AREA) == set(AreaType)


def test_every_type_has_a_turkish_label():
    assert set(service.MAINTENANCE_TYPE_LABELS) == set(MaintenanceType)
    for kind, label in LABELS.items():
        assert service.MAINTENANCE_TYPE_LABELS[kind] == label


@pytest.mark.parametrize(
    ("area_type", "maintenance_type"),
    [(kind, item) for kind, types in APPROVED.items() for item in types],
)
def test_a_plan_of_an_allowed_type_is_created(
    teknik_client: ApiClient, db_session: Session, area_type, maintenance_type
):
    facility = area(db_session, area_type)

    response = teknik_client.post(PLANS, json=plan_body(facility.facility_id, maintenance_type))

    assert response.status_code == 201, response.text
    assert response.json()["maintenance_type"] == maintenance_type


@pytest.mark.parametrize(
    ("area_type", "maintenance_type"),
    [
        (AreaType.TENIS, T.BICME),
        (AreaType.TENIS, T.POTA_KONTROLU),
        (AreaType.BASKETBOL, T.FILE_KONTROLU),
        (AreaType.HALI_SAHA, T.SU_ANALIZI),
        (AreaType.HALI_SAHA, T.HIJYEN_DEZENFEKSIYON),
        (AreaType.YUZME_HAVUZU, T.ZEMIN_TEMIZLIGI),
        (AreaType.FITNESS, T.TESISAT_KONTROLU),
        (AreaType.SOYUNMA_ODASI, T.CIHAZ_BAKIMI),
        (AreaType.DUS, T.BICME),
    ],
)
def test_a_plan_of_another_areas_type_is_refused_in_turkish(
    teknik_client: ApiClient, db_session: Session, area_type, maintenance_type
):
    facility = area(db_session, area_type)

    response = teknik_client.post(PLANS, json=plan_body(facility.facility_id, maintenance_type))

    assert response.status_code == 400
    message = response.json()["error"]["details"]["fields"]["maintenance_type"]
    assert message.startswith("Bu bakım türü bu alanın türüne uygun değil. Uygun türler: ")
    for allowed in APPROVED[area_type]:
        assert service.MAINTENANCE_TYPE_LABELS[allowed] in message


def test_an_unknown_type_is_still_refused(teknik_client: ApiClient, db_session: Session):
    facility = make_facility(db_session, area_type=AreaType.TENIS)

    response = teknik_client.post(PLANS, json=plan_body(facility.facility_id, "PARKE"))

    assert response.status_code == 400


# --- Records ----------------------------------------------------------------------------------


def test_a_record_of_an_allowed_type_and_a_free_repair_text_are_saved(
    teknik_client: ApiClient, db_session: Session
):
    court = make_facility(db_session, area_type=AreaType.BASKETBOL)

    typed = teknik_client.post(RECORDS, json=record_body(court.facility_id, "POTA_KONTROLU"))
    repair = teknik_client.post(
        RECORDS, json=record_body(court.facility_id, "Pota çemberi onarımı")
    )

    assert typed.status_code == 201, typed.text
    assert repair.status_code == 201, repair.text


def test_a_record_of_another_areas_type_is_refused(teknik_client: ApiClient, db_session: Session):
    pool = make_facility(db_session, area_type=AreaType.YUZME_HAVUZU)

    response = teknik_client.post(RECORDS, json=record_body(pool.facility_id, "BICME"))

    assert response.status_code == 400
    assert (
        "Uygun türler: Su Analizi (Klor / pH)"
        in (response.json()["error"]["details"]["fields"]["maintenance_type"])
    )


def test_equipment_records_are_not_checked_against_area_types(
    teknik_client: ApiClient, db_session: Session
):
    unit = make_equipment(db_session, serial=True)

    response = teknik_client.post(
        RECORDS,
        json={
            "equipment_id": unit.equipment_id,
            "maintenance_type": "SU_ANALIZI",
            "maintenance_date": today_local().isoformat(),
        },
    )

    assert response.status_code == 201, response.text


# --- Older plans (no data migration) ------------------------------------------------------------


def test_an_older_plan_of_another_type_keeps_working(teknik_client: ApiClient, db_session: Session):
    """A grass plan on a tennis court (made before #131) stays: listed, edited, recorded."""
    court = make_facility(db_session, area_type=AreaType.TENIS)
    old = make_maintenance_plan(db_session, court, maintenance_type=MaintenanceType.BICME)

    listed = teknik_client.get(PLANS, params={"facility_id": court.facility_id})
    edited = teknik_client.patch(f"{PLANS}/{old.plan_id}", json={"period_days": 14})
    recorded = teknik_client.post(
        RECORDS, json=record_body(court.facility_id, "BICME", plan_id=old.plan_id)
    )
    deactivated = teknik_client.patch(f"{PLANS}/{old.plan_id}", json={"is_active": False})

    assert [item["maintenance_type"] for item in listed.json()["items"]] == ["BICME"]
    assert edited.status_code == 200, edited.text
    assert recorded.status_code == 201, recorded.text
    assert recorded.json()["plan"]["last_date"] == today_local().isoformat()
    assert deactivated.status_code == 200, deactivated.text


def test_the_older_type_is_not_accepted_without_its_plan(
    teknik_client: ApiClient, db_session: Session
):
    court = make_facility(db_session, area_type=AreaType.TENIS)
    make_maintenance_plan(db_session, court, maintenance_type=MaintenanceType.BICME)

    response = teknik_client.post(RECORDS, json=record_body(court.facility_id, "BICME"))

    assert response.status_code == 400


# --- Due alerts and BR-12 --------------------------------------------------------------------


def test_due_alerts_name_the_new_type_in_turkish(db_session: Session):
    pool = make_facility(db_session, name="Kapalı Havuz", area_type=AreaType.YUZME_HAVUZU)
    plan = make_maintenance_plan(
        db_session,
        pool,
        maintenance_type=MaintenanceType.SU_ANALIZI,
        last_date=today_local() - timedelta(days=9),
        next_date=today_local() - timedelta(days=2),
    )

    check_maintenance_due(db_session)
    db_session.flush()

    [alert] = db_session.scalars(select(Alert).where(Alert.plan_id == plan.plan_id)).all()
    assert alert.alert_type == AlertType.BAKIM_GECIKTI
    assert "Kapalı Havuz — Su Analizi (Klor / pH)" in alert.message


def test_br_12_a_new_type_record_reopens_an_area_in_maintenance(
    teknik_client: ApiClient, db_session: Session
):
    court = make_facility(db_session, area_type=AreaType.TENIS)

    def change(status: str):
        return teknik_client.post(
            f"/api/v1/facilities/{court.facility_id}/status",
            json={"status": status, "reason": "Zemin bakımı"},
        )

    assert change("BAKIMDA").status_code == 200
    assert change("ACIK").status_code == 409  # BR-12: no record yet

    recorded = teknik_client.post(RECORDS, json=record_body(court.facility_id, "ZEMIN_TEMIZLIGI"))

    assert recorded.status_code == 201, recorded.text
    assert change("ACIK").status_code == 200
