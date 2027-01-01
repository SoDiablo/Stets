"""#134 scenarios 2, 3 and 7 through the real HTTP API: book, rent, enter, leave. Owner: Hussam.

Lina's credit function is still a stub (#125); scenario 2 replaces it to see what it is asked.
"""

from datetime import datetime, timedelta

import pytest

from app.core.models import RoleName
from app.core.time import frozen_time, to_iso_utc
from app.modules.access import member_qr
from app.modules.access.jobs import finish_reservations
from app.modules.assignments.jobs import mark_overdue
from app.modules.subscriptions import service as subscriptions
from tests.factories import make_member, make_user
from tests.integration.stock_consistency import stock_mismatches
from tests.integration.test_flows import API, new_product, ok, rule_error

START = datetime(2027, 1, 5, 15)  # 18:00 in Istanbul
HOUR = timedelta(hours=1)
DAY = timedelta(days=1)
RACKETS = 5


@pytest.fixture
def world(client_as, db_session):
    """A tennis court with a gate and rackets, set up by the staff; the people by role.

    `as_(role)` logs in again at the frozen moment, because a session ends after 30 minutes.
    """
    people = {
        role: make_user(db_session, role=role) for role in RoleName if role is not RoleName.UYE
    }
    people[RoleName.UYE] = make_member(db_session)

    class World:
        member = people[RoleName.UYE]

        @staticmethod
        def as_(role: RoleName):
            return client_as(user=people[role])

        def book(self, starts_at: datetime, rackets: int = 0):
            items = [{"equipment_id": self.racket, "quantity": rackets}] if rackets else []
            return self.as_(RoleName.UYE).post(
                f"{API}/reservations",
                json={
                    "facility_id": self.court,
                    "starts_at": to_iso_utc(starts_at),
                    "equipment": items,
                },
            )

        def scan(self, direction: str) -> dict:
            """The member's own QR, read by the gate reader (the API gives the code only as SVG)."""
            code = member_qr.create(self.member.user_id, self.member.session_version)
            return ok(
                self.as_(RoleName.TEKNIK_PERSONEL).post(
                    f"{API}/access/reader/scan",
                    json={"code": code, "facility_id": self.court, "direction": direction},
                )
            )

        def reservation_status(self, reservation_id: int) -> str:
            mine = ok(self.as_(RoleName.UYE).get(f"{API}/me/reservations"))
            rows = mine["upcoming"] + mine["past"]
            return next(r["status"] for r in rows if r["reservation_id"] == reservation_id)

        def zimmets(self) -> list[dict]:
            depo = self.as_(RoleName.DEPO_SORUMLUSU)
            person = self.member.person_id
            return ok(depo.get(f"{API}/persons/{person}/assignments"))["assignments"]

        def stock(self) -> int:
            depo = self.as_(RoleName.DEPO_SORUMLUSU)
            return ok(depo.get(f"{API}/equipment/{self.racket}"))["stock_qty"]

    world = World()
    with frozen_time(START - 3 * DAY):
        court = {
            "name": "Kort 1",
            "facility_type": "Tenis Kortu",
            "area_type": "TENIS",
            "qr_enabled": True,
        }
        yonetici = world.as_(RoleName.YONETICI)
        world.court = ok(yonetici.post(f"{API}/facilities", json=court), 201)["facility_id"]
        depo = world.as_(RoleName.DEPO_SORUMLUSU)
        world.racket = new_product(depo, "Tenis Raketi", RACKETS, min_stock=0)["equipment_id"]
        limit = {"area_type": "TENIS", "equipment_id": world.racket, "max_qty": 2}
        ok(depo.post(f"{API}/reservations/equipment-limits", json=limit))
    return world


def test_scenario_2_rackets_entry_exit_and_return(world, db_session, monkeypatch):
    used = []
    monkeypatch.setattr(
        subscriptions, "consume_credit", lambda _session, *ids: used.append(ids) or True
    )
    with frozen_time(START - DAY):
        booking = ok(world.book(START, rackets=2), 201)
        assert used == [(world.member.user_id, booking["reservation_id"])]  # one package hour
        assert [e["status"] for e in booking["equipment"]] == ["ATANDI"]
        (zimmet,) = world.zimmets()
        assert (zimmet["quantity"], zimmet["due_date"]) == (2, "2027-01-05")
        assert world.stock() == RACKETS - 2

    with frozen_time(START - timedelta(minutes=31)):
        assert not world.scan("GIRIS")["accepted"]
    with frozen_time(START - timedelta(minutes=30)):
        assert world.scan("GIRIS")["accepted"]
    with frozen_time(START + timedelta(minutes=55)):
        assert world.scan("CIKIS")["accepted"]
        ok(
            world.as_(RoleName.DEPO_SORUMLUSU).post(
                f"{API}/assignments/{zimmet['assignment_id']}/returns",
                json={"quantity": 2, "return_condition": "SAGLAM"},
            ),
            201,
        )
        assert world.stock() == RACKETS
        assert world.zimmets()[0]["status"] == "KAPANDI"

    with frozen_time(START + HOUR):
        finish_reservations(db_session)
        assert world.reservation_status(booking["reservation_id"]) == "TAMAMLANDI"
    assert stock_mismatches(db_session, [world.racket]) == []


def test_scenario_3_no_entry_is_a_no_show(world, db_session):
    with frozen_time(START - DAY):
        reservation_id = ok(world.book(START), 201)["reservation_id"]
    with frozen_time(START + timedelta(minutes=59)):
        finish_reservations(db_session)
        assert world.reservation_status(reservation_id) == "AKTIF"
    with frozen_time(START + HOUR):
        finish_reservations(db_session)
        assert world.reservation_status(reservation_id) == "GELMEDI"


def test_scenario_7_unreturned_rackets_block_the_next_booking(world, db_session):
    with frozen_time(START - DAY):
        ok(world.book(START, rackets=2), 201)
    with frozen_time(START + DAY):
        mark_overdue(db_session)
        assert world.zimmets()[0]["status"] == "GECIKMIS"
        rule_error(world.book(START + 2 * DAY), "BR-09")

        ok(
            world.as_(RoleName.YONETICI).post(
                f"{API}/persons/{world.member.person_id}/assignment-exceptions",
                json={"reason": "Raketleri yarın getirecek."},
            )
        )
        ok(world.book(START + 2 * DAY), 201)
        rule_error(world.book(START + 3 * DAY), "BR-09")  # the exception was for one booking
