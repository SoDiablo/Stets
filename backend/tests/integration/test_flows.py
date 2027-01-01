"""End-to-end flows across inventory, assignments and facilities — K2 (#29). Owner: Kusai.

Every test walks one flow of integration-map §6 through the real HTTP API (api-contracts §4–§6),
as the users of each role would, and ends with the stock consistency check (stock figures equal
the recorded movements, D-04).

WAITING FOR MEMBERS' CODE: each test starts with `waits_for(...)`. Until the listed issues are
merged it is skipped, and the reason names the issue, the owner and the missing endpoint or
function (`pytest tests/integration -rs`). Once they are merged the test runs by itself.

| Test                                   | Flow | Waits for                                  |
|----------------------------------------|------|--------------------------------------------|
| test_f1_assignment_takes_stock         | F1   | L2 L3 L4 L7 (Lina), H1 H2 (Hussam)         |
| test_f1_low_stock_alert_after_assign.  | F1   | + L5 (inside L7)                           |
| test_f2_mixed_partial_return           | F2   | + H3 (Hussam), F5 (Hilana, fault service)  |
| test_f2_overdue_and_closing_return     | F2   | + H3, H4 (Hussam)                          |
| test_f3_warehouse_fault_and_repair     | F3   | L2 L3 L4 L7 (Lina), F5 + F6 (Hilana)       |
| test_f4_maintenance_record_clears_alert| F4   | F1 F2 F3 F4 (Hilana)                       |
| test_f5_facility_status_rules          | F5   | F1 F5 (Hilana)                             |
| test_f6_dashboard_equals_sql_counts    | F6   | L4 (Lina), H2 (Hussam), F3 (Hilana)        |
| test_life_cycle_of_one_product         | all  | everything above                           |

Running since F0 + F1 and H1–H3 are merged (2026-12-11) — parts of the flows above, with the rows
of missing endpoints prepared directly by the test factories:
test_f1_passive_person_gets_no_assignment, test_f2_lost_return_closes_without_stock_change,
test_f5_status_rules_with_a_prepared_fault, test_f5_maintenance_must_be_recorded_before_reopening,
test_f6_assignment_numbers_equal_sql_counts.
"""

import itertools
from collections.abc import Callable
from datetime import UTC, datetime, time, timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.models import Alert, AlertStatus, AlertType, AuditLog, RoleName
from app.core.time import frozen_time, today_local, utc_now
from app.demo.readiness import not_ready
from app.modules.assignments.jobs import mark_overdue
from app.modules.facilities.faults.models import FaultStatus
from tests.clients import ApiClient
from tests.factories import (
    make_assignment,
    make_equipment,
    make_fault_report,
    make_maintenance_record,
)
from tests.integration.stock_consistency import stock_mismatches
from tests.integration.waiting import waits_for

API = "/api/v1"
_numbers = itertools.count(1)

INVENTORY = ("L2", "L3", "L4", "L7")
ASSIGNMENTS = ("H1", "H2")


# --- Small API helpers (contract shapes) --------------------------------------------------------


def ok(response, status: int = 200) -> dict:
    assert response.status_code == status, (
        f"{response.request.method} {response.request.url.path} -> {response.status_code}: "
        f"{response.text}"
    )
    return response.json()


def rule_error(response, rule: str) -> None:
    assert response.status_code == 409, response.text
    assert response.json()["error"]["rule"] == rule, response.text


def new_product(
    depo: ApiClient, name: str, quantity: int, min_stock: int = 2, serial: bool = False
) -> dict:
    """Category + product with an initial stock entry (FR-06, FR-07, FR-08).

    `serial=True` → a SERINO unit: one piece, with its own serial number (BR-05, D-12).
    """
    category = ok(
        depo.post(f"{API}/categories", json={"category_name": f"E2E Kategori {next(_numbers)}"}),
        201,
    )
    body = {
        "name": name,
        "category_id": category["category_id"],
        "track_type": "SERINO" if serial else "SAYIMLI",
        "unit": "adet",
        "min_stock": 0 if serial else min_stock,
        "initial_qty": quantity,
    }
    if serial:
        body["serial_no"] = f"E2E-{next(_numbers):06d}"
    return ok(depo.post(f"{API}/equipment", json=body), 201)


def product(api: ApiClient, equipment_id: int) -> dict:
    return ok(api.get(f"{API}/equipment/{equipment_id}"))


def new_person(depo: ApiClient, full_name: str) -> dict:
    return ok(
        depo.post(
            f"{API}/persons",
            json={
                "full_name": full_name,
                "person_type": "SPORCU",
                "team_unit": "U19",
                "phone": "0532 000 00 00",
            },
        ),
        201,
    )


def assign(depo: ApiClient, person: dict, equipment: dict, quantity: int, **extra):
    return depo.post(
        f"{API}/assignments",
        json={
            "person_id": person["person_id"],
            "equipment_id": equipment["equipment_id"],
            "quantity": quantity,
            **extra,
        },
    )


def give_back(depo: ApiClient, assignment: dict, quantity: int, condition: str, **extra):
    return depo.post(
        f"{API}/assignments/{assignment['assignment_id']}/returns",
        json={"quantity": quantity, "return_condition": condition, **extra},
    )


def move_fault(api: ApiClient, fault: dict, *statuses: str) -> dict:
    for status in statuses:
        fault = ok(
            api.post(f"{API}/faults/{fault['fault_id']}/transitions", json={"to_status": status})
        )
    return fault


def open_alerts(session: Session, alert_type: AlertType, **target: int) -> list[Alert]:
    statement = select(Alert).where(
        Alert.alert_type == alert_type, Alert.status.in_((AlertStatus.ACIK, AlertStatus.OKUNDU))
    )
    for column, value in target.items():
        statement = statement.where(getattr(Alert, column) == value)
    return list(session.scalars(statement))


def audited(session: Session, action: str) -> int:
    return session.scalar(select(func.count()).where(AuditLog.action == action)) or 0


def at_istanbul_noon(day) -> datetime:
    """A moment well inside `day` in Europe/Istanbul (UTC+3), as naive UTC."""
    return datetime.combine(day, time(9, 0), tzinfo=UTC)


# --- F1 — Assignment (SRS §8.2) ---------------------------------------------------------------


def test_f1_assignment_takes_stock(depo_client: ApiClient, db_session: Session):
    """Zimmet Ver: stock goes down in the same transaction; more than available is refused."""
    waits_for(*INVENTORY, *ASSIGNMENTS)
    ball = new_product(depo_client, "E2E Futbol Topu", quantity=10)
    person = new_person(depo_client, "Can Kaya")

    assignment = ok(assign(depo_client, person, ball, 3), 201)

    assert assignment["status"] == "ACIK"
    assert assignment["open_qty"] == 3
    assert product(depo_client, ball["equipment_id"])["stock_qty"] == 7
    assert audited(db_session, "ASSIGNMENT_CREATED") == 1

    rule_error(assign(depo_client, person, ball, 8), "BR-04")  # only 7 left
    assert product(depo_client, ball["equipment_id"])["stock_qty"] == 7
    assert stock_mismatches(db_session, [ball["equipment_id"]]) == []


def test_f1_over_stock_assignment_refused(depo_client: ApiClient, db_session: Session):
    """More than the available stock is refused with BR-04, and nothing changes (FR-17, BR-04).

    A serial-numbered item is a single unit: assigning 2 of it is refused with BR-05.
    """
    waits_for(*INVENTORY, *ASSIGNMENTS)
    ball = new_product(depo_client, "E2E Voleybol Topu", quantity=5)
    person = new_person(depo_client, "Selin Işık")

    refused = assign(depo_client, person, ball, 6)  # 6 > 5

    rule_error(refused, "BR-04")
    assert product(depo_client, ball["equipment_id"])["stock_qty"] == 5
    assert audited(db_session, "ASSIGNMENT_CREATED") == 0
    assert stock_mismatches(db_session, [ball["equipment_id"]]) == []

    serial = new_product(depo_client, "E2E Kaleci Eldiveni", quantity=1, serial=True)
    rule_error(assign(depo_client, person, serial, 2), "BR-05")


def test_f1_manager_exception_is_one_use(
    depo_client: ApiClient, yonetici_client: ApiClient, db_session: Session
):
    """A manager exception permits one overdue assignment, then BR-09 is restored."""
    ball = new_product(depo_client, "E2E Istisna Topu", quantity=5)
    person = new_person(depo_client, "Elif Sahin")
    yesterday = today_local() - timedelta(days=1)
    overdue = assign(
        depo_client,
        person,
        ball,
        1,
        issue_date=(yesterday - timedelta(days=2)).isoformat(),
        due_date=yesterday.isoformat(),
    )
    ok(overdue, 201)
    assert mark_overdue(db_session) == 1
    db_session.commit()

    rule_error(assign(depo_client, person, ball, 1), "BR-09")
    granted = yonetici_client.post(
        f"{API}/persons/{person['person_id']}/assignment-exceptions",
        json={"reason": "Client-approved exception"},
    )
    ok(granted)

    one = yonetici_client.post(
        f"{API}/assignments",
        json={
            "person_id": person["person_id"],
            "equipment_id": ball["equipment_id"],
            "quantity": 1,
        },
    )
    ok(one, 201)
    rule_error(
        yonetici_client.post(
            f"{API}/assignments",
            json={
                "person_id": person["person_id"],
                "equipment_id": ball["equipment_id"],
                "quantity": 1,
            },
        ),
        "BR-09",
    )


def test_f1_full_cycle_healthy_return(depo_client: ApiClient, db_session: Session):
    """S1 in one test: stock entry → assignment → healthy return; the stock comes back and the
    movements and the stored quantities agree (FR-08, FR-17, FR-18, FR-20, D-04)."""
    waits_for(*INVENTORY, *ASSIGNMENTS, "H3")
    ball = new_product(depo_client, "E2E Handbol Topu", quantity=10)
    person = new_person(depo_client, "Deniz Koç")

    assignment = ok(assign(depo_client, person, ball, 4), 201)
    assert product(depo_client, ball["equipment_id"])["stock_qty"] == 6

    returned = ok(give_back(depo_client, assignment, 4, "SAGLAM"), 201)

    assert returned["assignment"]["status"] == "KAPANDI"
    assert returned["assignment"]["returned_qty"] == 4
    assert returned["assignment"]["open_qty"] == 0
    assert returned["return"]["return_condition"] == "SAGLAM"
    assert returned["fault_id"] is None
    after = product(depo_client, ball["equipment_id"])
    assert (after["stock_qty"], after["faulty_qty"]) == (10, 0)
    assert audited(db_session, "ASSIGNMENT_CREATED") == 1
    assert audited(db_session, "ASSIGNMENT_RETURNED") == 1
    assert stock_mismatches(db_session, [ball["equipment_id"]]) == []


def test_f1_low_stock_alert_after_assignment(depo_client: ApiClient, db_session: Session):
    """An assignment that brings stock to the minimum raises one DUSUK_STOK alert (FR-12)."""
    waits_for(*INVENTORY, *ASSIGNMENTS)
    cones = new_product(depo_client, "E2E Huni", quantity=5, min_stock=3)
    person = new_person(depo_client, "Elif Şahin")

    ok(assign(depo_client, person, cones, 2), 201)  # 5 → 3 = minimum
    ok(assign(depo_client, person, cones, 1), 201)  # 3 → 2, still low: no second alert

    assert (
        len(open_alerts(db_session, AlertType.DUSUK_STOK, equipment_id=cones["equipment_id"])) == 1
    )
    assert stock_mismatches(db_session, [cones["equipment_id"]]) == []


def test_f1_passive_person_gets_no_assignment(depo_client: ApiClient, db_session: Session):
    """Person created and made passive through the API; Zimmet Ver refuses them before any stock
    function is called, so this part of F1 runs without the inventory module."""
    waits_for(*ASSIGNMENTS)
    equipment = make_equipment(db_session, stock_qty=10)
    person = new_person(depo_client, "Selin Işık")
    ok(depo_client.patch(f"{API}/persons/{person['person_id']}/status", json={"is_active": False}))

    refused = assign(depo_client, person, {"equipment_id": equipment.equipment_id}, 1)

    rule_error(refused, "FR-16")
    db_session.refresh(equipment)
    assert equipment.stock_qty == 10
    assert audited(db_session, "ASSIGNMENT_CREATED") == 0


# --- F2 — Return (FR-19, FR-20, BR-07, BR-08) ------------------------------------------------


def test_f2_lost_return_closes_without_stock_change(depo_client: ApiClient, db_session: Session):
    """KAYIP needs no stock or fault function (D-20). The assignment row is prepared directly."""
    waits_for("H3")
    equipment = make_equipment(db_session, stock_qty=8)
    prepared = make_assignment(db_session, equipment=equipment, quantity=2)
    assignment = {"assignment_id": prepared.assignment_id}

    rule_error(give_back(depo_client, assignment, 3, "KAYIP"), "BR-07")  # only 2 are out
    first = ok(give_back(depo_client, assignment, 1, "KAYIP"), 201)
    last = ok(give_back(depo_client, assignment, 1, "KAYIP"), 201)

    assert first["assignment"]["status"] == "ACIK"
    assert (last["assignment"]["status"], last["assignment"]["returned_qty"]) == ("KAPANDI", 2)
    db_session.refresh(equipment)
    assert (equipment.stock_qty, equipment.faulty_qty) == (8, 0)
    assert audited(db_session, "ASSIGNMENT_LOST") == 2


def test_f2_mixed_partial_return(depo_client: ApiClient, db_session: Session):
    """3 Sağlam back to stock, 1 Hasarlı becomes a fault (faulty stock), 1 Kayıp stays gone."""
    waits_for(*INVENTORY, *ASSIGNMENTS, "H3", "F0", "F5")
    vests = new_product(depo_client, "E2E Antrenman Yeleği", quantity=10)
    person = new_person(depo_client, "Mert Aydın")
    assignment = ok(assign(depo_client, person, vests, 5), 201)

    ok(give_back(depo_client, assignment, 3, "SAGLAM"), 201)
    damaged = ok(
        give_back(
            depo_client,
            assignment,
            1,
            "HASARLI",
            fault_description="Fermuar kopmuş",
            severity="ORTA",
        ),
        201,
    )
    rule_error(give_back(depo_client, assignment, 2, "KAYIP"), "BR-07")  # only 1 open
    closed = ok(give_back(depo_client, assignment, 1, "KAYIP"), 201)

    assert closed["assignment"]["status"] == "KAPANDI"
    assert closed["assignment"]["open_qty"] == 0
    fault = ok(depo_client.get(f"{API}/faults/{damaged['fault_id']}"))
    assert (fault["status"], fault["affected_qty"]) == ("ACIK", 1)
    after = product(depo_client, vests["equipment_id"])
    assert (after["stock_qty"], after["faulty_qty"]) == (8, 1)  # 10 − 5 + 3; 1 faulty; 1 lost
    assert audited(db_session, "ASSIGNMENT_LOST") == 1
    assert stock_mismatches(db_session, [vests["equipment_id"]]) == []


def test_f2_damaged_return_enters_unusable_list_then_disappears(
    depo_client: ApiClient, teknik_client: ApiClient, db_session: Session
):
    waits_for(*INVENTORY, *ASSIGNMENTS, "H3", "F5", "F6")
    equipment = new_product(depo_client, "E2E Liste Arizali Top", quantity=3)
    person = new_person(depo_client, "Ayse Demir")
    assignment = ok(assign(depo_client, person, equipment, 1), 201)
    damaged = ok(
        give_back(
            depo_client,
            assignment,
            1,
            "HASARLI",
            fault_description="Dikişleri açıldı",
            severity="YUKSEK",
        ),
        201,
    )

    listed = ok(depo_client.get(f"{API}/faults/unusable-equipment"))
    assert equipment["equipment_id"] in {row["equipment_id"] for row in listed["items"]}
    assert product(depo_client, equipment["equipment_id"])["faulty_qty"] == 1

    move_fault(
        teknik_client,
        {"fault_id": damaged["fault_id"]},
        "INCELEMEDE",
        "ONARIMDA",
        "COZULDU",
    )
    remaining = ok(depo_client.get(f"{API}/faults/unusable-equipment"))
    assert equipment["equipment_id"] not in {row["equipment_id"] for row in remaining["items"]}
    assert stock_mismatches(db_session, [equipment["equipment_id"]]) == []


def test_f2_overdue_and_closing_return(depo_client: ApiClient, db_session: Session):
    """Daily job marks the assignment overdue once (FR-21); the full return closes it and
    resolves the İade Gecikti alert."""
    waits_for(*INVENTORY, *ASSIGNMENTS, "H3", "H4")
    from app.modules.assignments.jobs import mark_overdue

    rackets = new_product(depo_client, "E2E Raket", quantity=4)
    person = new_person(depo_client, "Deniz Koç")
    today = today_local()
    assignment = ok(
        assign(depo_client, person, rackets, 2, due_date=(today + timedelta(days=1)).isoformat()),
        201,
    )

    with frozen_time(at_istanbul_noon(today + timedelta(days=3))):
        mark_overdue(db_session)
        mark_overdue(db_session)  # idempotent
    db_session.flush()

    overdue = ok(depo_client.get(f"{API}/assignments/{assignment['assignment_id']}"))
    assert overdue["status"] == "GECIKMIS"
    target = {"assignment_id": assignment["assignment_id"]}
    assert len(open_alerts(db_session, AlertType.IADE_GECIKTI, **target)) == 1

    closed = ok(give_back(depo_client, assignment, 2, "SAGLAM"), 201)
    assert closed["assignment"]["status"] == "KAPANDI"
    assert open_alerts(db_session, AlertType.IADE_GECIKTI, **target) == []
    assert stock_mismatches(db_session, [rackets["equipment_id"]]) == []


# --- F3 — Fault on warehouse equipment, repaired (FR-33–FR-36) -------------------------------


def test_f3_warehouse_fault_and_repair(
    depo_client: ApiClient, teknik_client: ApiClient, db_session: Session
):
    """2 units go to faulty stock; finishing the repair (F6) brings them back to usable stock."""
    waits_for(*INVENTORY, "F5", "F6")
    nets = new_product(depo_client, "E2E Kale Filesi", quantity=10)

    fault = ok(
        teknik_client.post(
            f"{API}/faults",
            json={
                "equipment_id": nets["equipment_id"],
                "description": "Yırtık",
                "severity": "YUKSEK",
                "affected_qty": 2,
            },
        ),
        201,
    )
    reported = product(depo_client, nets["equipment_id"])
    assert (reported["stock_qty"], reported["faulty_qty"]) == (8, 2)

    fault = move_fault(teknik_client, fault, "INCELEMEDE", "ONARIMDA", "COZULDU")

    assert fault["status"] == "COZULDU"
    repaired = product(depo_client, nets["equipment_id"])
    assert (repaired["stock_qty"], repaired["faulty_qty"]) == (10, 0)
    again = teknik_client.post(
        f"{API}/faults/{fault['fault_id']}/transitions", json={"to_status": "ONARIMDA"}
    )
    assert again.status_code == 409  # Çözüldü is final
    assert stock_mismatches(db_session, [nets["equipment_id"]]) == []


# --- F4 — Maintenance record (SRS §8.3) --------------------------------------------------------


def test_f4_maintenance_record_clears_alert(
    yonetici_client: ApiClient, teknik_client: ApiClient, db_session: Session
):
    """Plan due tomorrow → Bakım Yaklaşıyor; recording the work moves the next date and
    resolves the alert (FR-27–FR-30)."""
    waits_for("F1", "F2", "F3", "F4")
    from app.modules.facilities.jobs import check_maintenance_due

    today = today_local()
    field = ok(
        yonetici_client.post(
            f"{API}/facilities",
            json={"name": "E2E Saha 1", "facility_type": "Futbol Sahası", "area_type": "HALI_SAHA"},
        ),
        201,
    )
    plan = ok(
        teknik_client.post(
            f"{API}/maintenance-plans",
            json={
                "facility_id": field["facility_id"],
                "maintenance_type": "BICME",
                "period_days": 7,
                "last_date": (today - timedelta(days=6)).isoformat(),
            },
        ),
        201,
    )
    assert plan["next_date"] == (today + timedelta(days=1)).isoformat()

    check_maintenance_due(db_session)
    check_maintenance_due(db_session)  # idempotent
    db_session.flush()
    assert len(open_alerts(db_session, AlertType.BAKIM_YAKLASIYOR, plan_id=plan["plan_id"])) == 1

    future = teknik_client.post(
        f"{API}/maintenance-records",
        json={
            "plan_id": plan["plan_id"],
            "facility_id": field["facility_id"],
            "maintenance_type": "BICME",
            "maintenance_date": (today + timedelta(days=1)).isoformat(),
        },
    )
    assert future.status_code in (400, 409), future.text  # BR-13: not in the future

    recorded = ok(
        teknik_client.post(
            f"{API}/maintenance-records",
            json={
                "plan_id": plan["plan_id"],
                "facility_id": field["facility_id"],
                "maintenance_type": "BICME",
                "maintenance_date": today.isoformat(),
            },
        ),
        201,
    )
    assert recorded["plan"]["next_date"] == (today + timedelta(days=7)).isoformat()
    assert open_alerts(db_session, AlertType.BAKIM_YAKLASIYOR, plan_id=plan["plan_id"]) == []


# --- F5 — Facility status change (FR-25, BR-12) ------------------------------------------------


def test_f5_facility_status_rules(
    yonetici_client: ApiClient, teknik_client: ApiClient, db_session: Session
):
    """A reason is required; a facility with an open fault cannot be opened again."""
    waits_for("F1", "F5")
    field = ok(
        yonetici_client.post(
            f"{API}/facilities",
            json={"name": "E2E Saha 2", "facility_type": "Futbol Sahası", "area_type": "HALI_SAHA"},
        ),
        201,
    )
    url = f"{API}/facilities/{field['facility_id']}/status"

    assert teknik_client.post(url, json={"status": "ARIZALI"}).status_code == 400  # no reason
    ok(teknik_client.post(url, json={"status": "ARIZALI", "reason": "Kale direği kırık"}))
    fault = ok(
        teknik_client.post(
            f"{API}/faults",
            json={
                "facility_id": field["facility_id"],
                "description": "Kale direği kırık",
                "severity": "YUKSEK",
            },
        ),
        201,
    )
    rule_error(teknik_client.post(url, json={"status": "ACIK", "reason": "Onarıldı"}), "BR-12")

    move_fault(teknik_client, fault, "INCELEMEDE", "ONARIMDA", "COZULDU")
    reopened = ok(teknik_client.post(url, json={"status": "ACIK", "reason": "Onarıldı"}))

    assert reopened["status"] == "ACIK"
    history = ok(teknik_client.get(f"{API}/facilities/{field['facility_id']}/status-history"))
    assert [row["new_status"] for row in history["items"]][:2] in (
        ["ACIK", "ARIZALI"],
        ["ARIZALI", "ACIK"],
    )


def test_f5_status_rules_with_a_prepared_fault(
    yonetici_client: ApiClient,
    teknik_client: ApiClient,
    depo_client: ApiClient,
    db_session: Session,
):
    """The part of F5 that runs without the fault endpoints (F5 #21): the fault row is prepared
    and closed directly. Yönetici defines, Teknik changes the status, Depo only reads."""
    waits_for("F1")
    body = {"name": "E2E Işıklı Saha", "facility_type": "Futbol Sahası", "area_type": "HALI_SAHA"}
    assert teknik_client.post(f"{API}/facilities", json=body).status_code == 403  # BR-17
    field = ok(yonetici_client.post(f"{API}/facilities", json=body), 201)
    facility_id = field["facility_id"]
    url = f"{API}/facilities/{facility_id}/status"

    def available() -> set[int]:
        page = ok(depo_client.get(f"{API}/facilities", params={"available_only": "true"}))
        return {item["facility_id"] for item in page["items"]}

    assert facility_id in available()
    assert teknik_client.post(url, json={"status": "ARIZALI"}).status_code == 400  # no reason
    broken = {"status": "ARIZALI", "reason": "Kale direği kırık"}
    assert depo_client.post(url, json=broken).status_code == 403
    ok(teknik_client.post(url, json=broken))
    fault = make_fault_report(db_session, facility_id=facility_id)

    assert facility_id not in available()  # FR-26
    assert ok(depo_client.get(f"{API}/facilities/{facility_id}"))["open_fault_count"] == 1
    reopen = {"status": "ACIK", "reason": "Onarıldı"}
    rule_error(teknik_client.post(url, json=reopen), "BR-12")

    fault.status = FaultStatus.COZULDU
    fault.resolved_at = utc_now()
    db_session.flush()
    assert ok(teknik_client.post(url, json=reopen))["status"] == "ACIK"

    assert facility_id in available()
    history = ok(depo_client.get(f"{API}/facilities/{facility_id}/status-history"))["items"]
    assert {(row["old_status"], row["new_status"]) for row in history} == {
        ("ACIK", "ARIZALI"),
        ("ARIZALI", "ACIK"),
    }
    assert audited(db_session, "FACILITY_STATUS_CHANGED") == 2  # refused attempts write nothing


def test_f5_maintenance_must_be_recorded_before_reopening(
    yonetici_client: ApiClient, teknik_client: ApiClient, db_session: Session
):
    """BAKIMDA → ACIK needs a maintenance record (BR-12, D-13). The record is prepared directly
    until POST /maintenance-records exists (F3 #19)."""
    waits_for("F1")
    field = ok(
        yonetici_client.post(
            f"{API}/facilities",
            json={
                "name": "E2E Yan Saha",
                "facility_type": "Futbol Sahası",
                "area_type": "HALI_SAHA",
            },
        ),
        201,
    )
    url = f"{API}/facilities/{field['facility_id']}/status"
    ok(teknik_client.post(url, json={"status": "BAKIMDA", "reason": "Çim bakımı"}))
    reopen = {"status": "ACIK", "reason": "Bakım bitti"}
    rule_error(teknik_client.post(url, json=reopen), "BR-12")

    make_maintenance_record(db_session, facility_id=field["facility_id"])

    assert ok(teknik_client.post(url, json=reopen))["status"] == "ACIK"
    detail = ok(teknik_client.get(f"{API}/facilities/{field['facility_id']}"))
    assert detail["last_maintenance_date"] == today_local().isoformat()


# --- F6 — Dashboard with real providers (FR-38) ------------------------------------------------

# Approved by Kusai (2026-12-10, issue #24): "Aktif Zimmet" counts every assignment still out
# (ACIK and GECIKMIS); "Gecikmiş İade" counts GECIKMIS only, so an overdue one is in both.
OPEN_ASSIGNMENT_STATUSES = ("ACIK", "GECIKMIS")


def sql_counts(session: Session) -> dict[str, int]:
    """Independent SQL counts for AT-FR-38 (not through any module's code)."""
    from app.modules.assignments.models import Assignment
    from app.modules.facilities.faults.models import FaultReport
    from app.modules.facilities.maintenance.models import MaintenancePlan
    from app.modules.inventory.models import Equipment

    def count(statement) -> int:
        return session.scalar(select(func.count()).select_from(statement.subquery())) or 0

    today = today_local()
    active = select(Equipment).where(Equipment.status == "AKTIF")
    open_assignments = select(Assignment).where(Assignment.status.in_(OPEN_ASSIGNMENT_STATUSES))
    active_plans = select(MaintenancePlan).where(MaintenancePlan.is_active.is_(True))
    warehouse = session.scalar(
        select(func.coalesce(func.sum(Equipment.stock_qty + Equipment.faulty_qty), 0)).where(
            Equipment.status == "AKTIF"
        )
    )
    out = session.scalar(
        select(func.coalesce(func.sum(Assignment.quantity - Assignment.returned_qty), 0)).where(
            Assignment.status.in_(OPEN_ASSIGNMENT_STATUSES)
        )
    )
    return {
        "total_products": count(active),
        "total_quantity": int(warehouse) + int(out),
        "low_stock_products": count(
            active.where(
                Equipment.track_type == "SAYIMLI", Equipment.stock_qty <= Equipment.min_stock
            )
        ),
        "active_assignments": count(open_assignments),
        "overdue_assignments": count(select(Assignment).where(Assignment.status == "GECIKMIS")),
        "open_faults": count(
            select(FaultReport).where(FaultReport.status.not_in(("COZULDU", "HURDA")))
        ),
        "upcoming_maintenance": count(
            active_plans.where(MaintenancePlan.next_date.between(today, today + timedelta(days=3)))
        ),
        "overdue_maintenance": count(active_plans.where(MaintenancePlan.next_date < today)),
    }


def test_f6_dashboard_equals_sql_counts(
    client_as: Callable[..., ApiClient], depo_client: ApiClient, db_session: Session
):
    waits_for("L4", "H2", "F3", *INVENTORY, *ASSIGNMENTS)
    ball = new_product(depo_client, "E2E Basketbol Topu", quantity=6, min_stock=4)
    ok(assign(depo_client, new_person(depo_client, "Ece Yurt"), ball, 2), 201)

    summary = ok(client_as(RoleName.YONETICI).get(f"{API}/dashboard/summary"))

    assert {key: summary[key] for key in sql_counts(db_session)} == sql_counts(db_session)


def test_f6_assignment_numbers_equal_sql_counts(yonetici_client: ApiClient, db_session: Session):
    """The assignment part of the dashboard runs on Hussam's real stats() (H2); the numbers of
    modules that are not merged stay null (never a made-up 0)."""
    waits_for("H2")
    today = today_local()
    for status, due in (("ACIK", 5), ("ACIK", 9), ("GECIKMIS", -2)):
        make_assignment(
            db_session,
            status=status,
            issue_date=today - timedelta(days=10),
            due_date=today + timedelta(days=due),
        )
    make_assignment(db_session, status="KAPANDI", returned_qty=1)

    summary = ok(yonetici_client.get(f"{API}/dashboard/summary"))

    expected = sql_counts(db_session)
    assert (expected["active_assignments"], expected["overdue_assignments"]) == (3, 1)
    assert summary["active_assignments"] == expected["active_assignments"]
    assert summary["overdue_assignments"] == expected["overdue_assignments"]
    if not_ready("L4"):
        assert summary["total_products"] is None and summary["total_quantity"] is None


# --- Whole life cycle (SRS life-cycle walk-through) -------------------------------------------


def test_life_cycle_of_one_product(
    depo_client: ApiClient, teknik_client: ApiClient, db_session: Session
):
    """Entry → assignment → damaged return → repair → assigned again → returned. Afterwards the
    stored stock equals the movements and nothing needed a manual database edit."""
    waits_for(*INVENTORY, *ASSIGNMENTS, "H3", "F0", "F5", "F6")
    bags = new_product(depo_client, "E2E Spor Çantası", quantity=6)
    person = new_person(depo_client, "Kerem Öz")

    first = ok(assign(depo_client, person, bags, 4), 201)
    ok(give_back(depo_client, first, 3, "SAGLAM"), 201)
    damaged = ok(
        give_back(
            depo_client, first, 1, "HASARLI", fault_description="Askı koptu", severity="DUSUK"
        ),
        201,
    )
    move_fault(
        teknik_client, {"fault_id": damaged["fault_id"]}, "INCELEMEDE", "ONARIMDA", "COZULDU"
    )

    second = ok(assign(depo_client, person, bags, 6), 201)  # repaired unit is usable again
    ok(give_back(depo_client, second, 6, "SAGLAM"), 201)

    final = product(depo_client, bags["equipment_id"])
    assert (final["stock_qty"], final["faulty_qty"]) == (6, 0)
    assert stock_mismatches(db_session, [bags["equipment_id"]]) == []


# --- UI-6 / F2 — Scrap request end to end ------------------------------------------------------


def test_ui6_scrap_request_flow(
    depo_client: ApiClient,
    teknik_client: ApiClient,
    yonetici_client: ApiClient,
    db_session: Session,
):
    """UI-6 / F2: the request rules hold from the request to the approval.

    Technical Personel asks for the scrap of 1 of the 2 faulty units; a second waiting request
    for the same fault is refused; the Depo Sorumlusu approves it (P3-L4), the fault becomes
    Hurda, the unit
    leaves the faulty stock and the movement is written.
    """
    waits_for(*INVENTORY, "F5", "F6")
    nets = new_product(depo_client, "E2E Hurda Kramponu", quantity=10)

    fault = ok(
        teknik_client.post(
            f"{API}/faults",
            json={
                "equipment_id": nets["equipment_id"],
                "description": "Tabanı çatlak",
                "severity": "ORTA",
                "affected_qty": 2,
            },
        ),
        201,
    )
    fault = move_fault(teknik_client, fault, "INCELEMEDE", "ONARIMDA")
    assert product(depo_client, nets["equipment_id"])["faulty_qty"] == 2

    # More than the fault covers is refused (409 BR-01).
    too_much = teknik_client.post(
        f"{API}/faults/{fault['fault_id']}/scrap-requests",
        json={"quantity": 3, "reason": "Onarılamıyor"},
    )
    assert too_much.status_code == 409, too_much.text
    assert (
        too_much.json()["error"]["message"]
        == "Hurda miktarı arızanın kapsadığı miktardan fazla olamaz."
    )

    request = ok(
        teknik_client.post(
            f"{API}/faults/{fault['fault_id']}/scrap-requests",
            json={"quantity": 1, "reason": "Onarılamıyor"},
        ),
        201,
    )
    assert request["status"] == "BEKLIYOR"

    # A second waiting request for the same fault is refused (409).
    second = teknik_client.post(
        f"{API}/faults/{fault['fault_id']}/scrap-requests",
        json={"quantity": 1, "reason": "Onarılamıyor"},
    )
    assert second.status_code == 409, second.text
    assert second.json()["error"]["message"] == "Bu arıza için bekleyen bir hurda talebi var."

    # The fault detail shows the request to every role.
    detail = teknik_client.get(f"{API}/faults/{fault['fault_id']}").json()
    assert [item["status"] for item in detail["scrap_requests"]] == ["BEKLIYOR"]
    assert detail["scrap_requests"][0]["reason"] == "Onarılamıyor"

    # The Yönetici can no longer decide (P3-L4); the Depo Sorumlusu approves: the fault becomes
    # Hurda and the unit leaves the faulty stock.
    path = f"{API}/faults/scrap-requests/{request['request_id']}/approve"
    assert yonetici_client.post(path, json={}).status_code == 403
    approved = ok(depo_client.post(path, json={}))
    assert approved["status"] == "ONAYLANDI"
    assert product(depo_client, nets["equipment_id"])["faulty_qty"] == 1
    assert audited(db_session, "FAULT_SCRAPPED") >= 1
    assert stock_mismatches(db_session, [nets["equipment_id"]]) == []


@pytest.fixture(autouse=True)
def _flows_need_the_real_providers():
    """The dashboard test must use the members' real stats(), never test stubs."""
    from app.main import app
    from app.modules.dashboard import service

    assert service.default_providers not in app.dependency_overrides
    yield
