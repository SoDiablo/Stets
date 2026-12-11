"""Load the presentation data (K3, #30). Owner: Kusai.

In backend/, after `alembic upgrade head`, on a database without products:

    python -m app.demo --check    # list steps: ready / waiting for <member PR> / not written yet
    python -m app.demo            # run every ready step, then list what is still missing

Steps call the members' service functions with their request schemas — the code behind the API
endpoints — so validation, stock figures, movements, alerts and audit rows are the same as for a
user; no hand-written rows. The steps written so far skip what already exists, so the command can
be run again when more steps become ready.
Refused when APP_ENV=production (same rule as app.seed).
"""

import sys
from collections.abc import Callable
from dataclasses import asdict, dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_sessionmaker
from app.core.models import RoleName, User
from app.demo import data
from app.demo.readiness import not_ready
from app.modules.assignments import service as assignments_service
from app.modules.assignments.models import Person
from app.modules.assignments.schemas import PersonCreate
from app.modules.facilities.facilities import service as facilities_service
from app.modules.facilities.facilities.models import Facility
from app.modules.facilities.facilities.schemas import FacilityCreate
from app.modules.inventory.models import Equipment
from app.seed import DEMO_USERS, SeedError, demo_password_from, seed_demo_data

READY, WAITING, NOT_WRITTEN = "hazır", "bekliyor", "yazılmadı"


@dataclass(frozen=True)
class Step:
    title: str
    needs: tuple[str, ...]  # deliverable keys (app/demo/readiness.py)
    run: Callable[[Session, str], None] | None  # None: step body comes when `needs` are merged

    def status(self) -> tuple[str, str]:
        missing = not_ready(*self.needs)
        if missing:
            return WAITING, " | ".join(missing)
        if self.run is None:
            return NOT_WRITTEN, "üyelerin kodu hazır; adım K3'te yazılacak"
        return READY, ""


def _users_and_categories(session: Session, demo_password: str) -> None:
    seed_demo_data(session, demo_password)


def _demo_user(session: Session, role: RoleName) -> User:
    """The demo account of a role (step 1): the record's author in the audit log."""
    email = next(email for _, email, user_role in DEMO_USERS if user_role == role)
    return session.scalars(select(User).where(User.email == email)).one()


def _persons(session: Session, _demo_password: str) -> None:
    """data.PERSONS, created by the Depo Sorumlusu; names that already exist are skipped."""
    depo = _demo_user(session, RoleName.DEPO_SORUMLUSU)
    existing = set(session.scalars(select(Person.full_name)))
    for person in data.PERSONS:
        if person.full_name not in existing:
            assignments_service.create_person(session, depo, PersonCreate(**asdict(person)))


def _facilities(session: Session, _demo_password: str) -> None:
    """data.FACILITIES, defined by the Yönetici (BR-17); names that already exist are skipped."""
    yonetici = _demo_user(session, RoleName.YONETICI)
    existing = set(session.scalars(select(Facility.name)))
    for facility in data.FACILITIES:
        if facility.name not in existing:
            facilities_service.create_facility(
                session, yonetici, FacilityCreate(**asdict(facility))
            )


# The order matters: later steps use what earlier ones created. Data: app/demo/data.py.
STEPS: tuple[Step, ...] = (
    Step("Kullanıcılar (rol başına bir demo hesabı) ve kategoriler", (), _users_and_categories),
    Step("Ürünler ve başlangıç stoku (data.PRODUCTS)", ("L2", "L3", "L4"), None),
    Step("Kişiler (data.PERSONS)", ("H1",), _persons),
    Step("Sahalar (data.FACILITIES)", ("F1",), _facilities),
    Step("Bakım planları ve son bakım kayıtları (data.PLANS)", ("F2", "F3"), None),
    Step("Zimmetler (data.LOANS)", ("L7", "H2"), None),
    Step("İadeler: Sağlam, Hasarlı (arıza açar), Kayıp", ("H3", "F0", "F5"), None),
    Step("Depoda arıza ve onarım; bir saha arızası", ("F5", "F6"), None),
    Step("Gecikme ve bakım uyarıları (günlük işler)", ("H4", "F4"), None),
)


def report(steps: tuple[Step, ...] = STEPS) -> list[str]:
    lines = []
    for number, step in enumerate(steps, start=1):
        status, detail = step.status()
        lines.append(f"{number}. [{status}] {step.title}" + (f" — {detail}" if detail else ""))
    return lines


def database_is_empty(session: Session) -> bool:
    """No product yet: the presentation data is loaded once, into a fresh database."""
    return (session.scalar(select(func.count()).select_from(Equipment)) or 0) == 0


def run(session: Session, demo_password: str, steps: tuple[Step, ...] = STEPS) -> list[str]:
    """Run the ready steps in order and commit after each; return the titles that ran."""
    done = []
    for step in steps:
        if step.status()[0] != READY:
            continue
        step.run(session, demo_password)  # type: ignore[misc]  # READY implies run is set
        session.commit()
        done.append(step.title)
    return done


def main(argv: list[str]) -> int:
    print("\n".join(report()))
    if "--check" in argv:
        return 0
    try:
        demo_password = demo_password_from(get_settings())
    except SeedError as error:
        print(f"Demo verisi yüklenmedi: {error}")
        return 1
    with get_sessionmaker()() as session:
        if not database_is_empty(session):
            print("Demo verisi yüklenmedi: veritabanında ürün var (boş bir veritabanı gerekir).")
            return 1
        done = run(session, demo_password)
    print(f"\n{len(done)}/{len(STEPS)} adım yüklendi.")
    return 0 if len(done) == len(STEPS) else 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
