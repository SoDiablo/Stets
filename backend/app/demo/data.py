"""Presentation data set (K3, #30). Owner: Kusai.

Fictional people and places only (D-23): no student, teacher or team member names, only
@stets.local addresses. Dates are relative to the day the data is loaded, so the dashboard shows
low stock, an overdue return and overdue maintenance on presentation day too.

Every step of `python -m app.demo` creates its rows through the members' SERVICE functions, so the
stock figures, the movements, the alerts and the audit rows are the same as after a real user
worked. No row is written by hand.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Product:
    name: str
    category: str  # one of app.seed.CATEGORY_NAMES
    quantity: int
    min_stock: int
    unit: str = "adet"
    """A serial-numbered unit: one piece with its own serial number (BR-05, D-12)."""
    serial: bool = False
    """A product that starts with no stock at all."""
    empty: bool = False


@dataclass(frozen=True)
class Person:
    full_name: str
    person_type: str  # PERSONEL | SPORCU
    team_unit: str
    phone: str = ""


@dataclass(frozen=True)
class Facility:
    name: str
    facility_type: str
    surface_type: str
    location: str
    capacity: int
    area_type: str  # P3-Hi1 (#130): required when a facility is created
    qr_enabled: bool = False
    parent: str | None = None  # a support area: the sport area it serves


@dataclass(frozen=True)
class Plan:
    facility: str
    maintenance_type: str  # database-schema §4 codes
    period_days: int
    """Days since the last maintenance; next date = last date + period."""
    last_done_days_ago: int
    """The plan that is already late: its next date lies in the past."""
    overdue: bool = False


@dataclass(frozen=True)
class Loan:
    person: str
    product: str
    quantity: int
    issued_days_ago: int
    due_in_days: int  # negative = already overdue on presentation day
    """Days after the issue date when the units come back (a closed assignment)."""
    returned_after_days: int | None = None
    """How the units came back."""
    return_condition: str | None = None  # SAGLAM | HASARLI | KAYIP
    fault_description: str = ""
    severity: str = "ORTA"


PRODUCTS: tuple[Product, ...] = (
    Product("Futbol Topu", "Top", quantity=24, min_stock=10),
    Product("Basketbol Topu", "Top", quantity=12, min_stock=4),
    # At the minimum: one low-stock alert (FR-12).
    Product("Voleybol Topu", "Top", quantity=6, min_stock=6),
    Product("Krampon 42", "Krampon", quantity=8, min_stock=3),
    Product("Antrenman Yeleği", "Tekstil", quantity=40, min_stock=15),
    Product("Huni Seti", "Antrenman Malzemesi", quantity=10, min_stock=2),
    # One piece with a serial number (BR-05, D-12).
    Product("Kaleci Eldiveni", "Aksesuar", quantity=1, min_stock=0, serial=True),
    # No stock: the list shows it as empty (FR-11).
    Product("Maç Forması", "Forma", quantity=0, min_stock=10, empty=True),
)

PERSONS: tuple[Person, ...] = (
    Person("Can Kaya", "SPORCU", "U19", "0532 000 00 01"),
    Person("Elif Şahin", "SPORCU", "Kadın A Takımı", "0532 000 00 02"),
    Person("Mert Aydın", "SPORCU", "U17", "0532 000 00 03"),
    Person("Deniz Koç", "PERSONEL", "Antrenör", "0532 000 00 04"),
    Person("Ece Yurt", "PERSONEL", "Malzemeci", "0532 000 00 05"),
)

FACILITIES: tuple[Facility, ...] = (
    Facility("Ana Saha", "Futbol Sahası", "Doğal Çim", "Kuzey", 22, "HALI_SAHA"),
    Facility("Yan Saha", "Futbol Sahası", "Sentetik Çim", "Güney", 14, "HALI_SAHA"),
    Facility("Spor Salonu", "Kapalı Salon", "Parke", "Ana Bina", 30, "BASKETBOL"),
    Facility("Tenis Kortu", "Tenis Kortu", "Sert Zemin", "Doğu", 4, "TENIS", qr_enabled=True),
    Facility("Voleybol Sahası", "Kapalı Salon", "Parke", "Ana Bina", 14, "VOLEYBOL"),
    Facility(
        "Yüzme Havuzu", "Kapalı Havuz", "Seramik", "Batı", 30, "YUZME_HAVUZU", qr_enabled=True
    ),
    Facility(
        "Fitness Salonu", "Kapalı Salon", "Kauçuk", "Ana Bina", 40, "FITNESS", qr_enabled=True
    ),
    Facility(
        "Soyunma Odası 1",
        "Soyunma Odası",
        "Seramik",
        "Kuzey",
        20,
        "SOYUNMA_ODASI",
        parent="Ana Saha",
    ),
    Facility(
        "Soyunma Odası 2",
        "Soyunma Odası",
        "Seramik",
        "Ana Bina",
        20,
        "SOYUNMA_ODASI",
        parent="Spor Salonu",
    ),
    Facility(
        "Havuz Soyunma Odası",
        "Soyunma Odası",
        "Seramik",
        "Batı",
        25,
        "SOYUNMA_ODASI",
        parent="Yüzme Havuzu",
    ),
)

PLANS: tuple[Plan, ...] = (
    # Due in two days: "Bakım Yaklaşıyor" (FR-30).
    Plan("Ana Saha", "BICME", period_days=7, last_done_days_ago=5),
    # Already late: "Bakım Gecikti" (FR-30).
    Plan("Ana Saha", "HAVALANDIRMA", period_days=30, last_done_days_ago=32, overdue=True),
    Plan("Yan Saha", "SULAMA", period_days=3, last_done_days_ago=1),
)

# Two maintenance records that are already done (FR-29, FR-31).
RECORDS: tuple[tuple[str, str, int, str], ...] = (
    ("Ana Saha", "BICME", 5, "Çim biçildi, saha çizgileri yenilendi."),
    ("Yan Saha", "SULAMA", 1, "Sulama yapıldı, toprak nemlendirildi."),
)

LOANS: tuple[Loan, ...] = (
    # Open, plenty of time left.
    Loan("Can Kaya", "Futbol Topu", 2, issued_days_ago=3, due_in_days=27),
    # Due tomorrow.
    Loan("Mert Aydın", "Antrenman Yeleği", 5, issued_days_ago=10, due_in_days=1),
    # Already late: the daily job marks it GECIKMIS (FR-21).
    Loan("Elif Şahin", "Kaleci Eldiveni", 1, issued_days_ago=40, due_in_days=-10),
    # Closed: the units came back healthy (FR-19, FR-20).
    Loan(
        "Deniz Koç",
        "Huni Seti",
        4,
        issued_days_ago=12,
        due_in_days=18,
        returned_after_days=10,
        return_condition="SAGLAM",
    ),
    # Closed with a damaged return: a fault was opened automatically (FR-20, BR-08).
    Loan(
        "Ece Yurt",
        "Krampon 42",
        2,
        issued_days_ago=15,
        due_in_days=15,
        returned_after_days=12,
        return_condition="HASARLI",
        fault_description="Çiviler kopmuş, kullanılamaz durumda.",
        severity="ORTA",
    ),
    # Closed with a lost item: no stock change (D-20).
    Loan(
        "Can Kaya",
        "Basketbol Topu",
        1,
        issued_days_ago=20,
        due_in_days=10,
        returned_after_days=18,
        return_condition="KAYIP",
    ),
)

# One warehouse fault still in repair, one already fixed (FR-33, FR-36).
# The products differ from the Hasarlı return's product, so the two faults stay separate, and
# both have usable stock, because a fault needs it (BR-01).
FAULTS: tuple[tuple[str, int, str, str, str], ...] = (
    # product, quantity, description, severity, status (ACIK | INCELEMEDE | ONARIMDA | COZULDU)
    ("Voleybol Topu", 2, "Toplarda çatlak var, oyun için uygun değil.", "ORTA", "ONARIMDA"),
    ("Antrenman Yeleği", 1, "Yeleğin fermuarı takılmıyor.", "DUSUK", "COZULDU"),
)
