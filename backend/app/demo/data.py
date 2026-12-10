"""Presentation data set (K3, #30). Owner: Kusai.

Fictional people and places only (D-23): no student, teacher or team member names, only
@stets.local addresses. Dates are relative to the day the data is loaded, so the dashboard shows
upcoming maintenance and overdue returns on presentation day too.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Product:
    name: str
    category: str  # one of app.seed.CATEGORY_NAMES
    quantity: int
    min_stock: int
    unit: str = "adet"


@dataclass(frozen=True)
class Person:
    full_name: str
    person_type: str  # PERSONEL | SPORCU
    team_unit: str


@dataclass(frozen=True)
class Facility:
    name: str
    facility_type: str
    surface_type: str
    capacity: int


@dataclass(frozen=True)
class Plan:
    facility: str
    maintenance_type: str  # database-schema §4 codes
    period_days: int
    last_done_days_ago: int  # next date = last + period → chosen to be soon or overdue


@dataclass(frozen=True)
class Loan:
    person: str
    product: str
    quantity: int
    issued_days_ago: int
    due_in_days: int  # negative = already overdue on presentation day


PRODUCTS: tuple[Product, ...] = (
    Product("Futbol Topu", "Top", quantity=24, min_stock=10),
    Product("Basketbol Topu", "Top", quantity=12, min_stock=4),
    Product("Voleybol Topu", "Top", quantity=6, min_stock=6),  # at the minimum → Düşük Stok
    Product("Krampon 42", "Krampon", quantity=8, min_stock=3),
    Product("Antrenman Yeleği", "Tekstil", quantity=40, min_stock=15),
    Product("Huni Seti", "Antrenman Malzemesi", quantity=10, min_stock=2),
    Product("Kaleci Eldiveni", "Aksesuar", quantity=5, min_stock=2),
    Product("Maç Forması", "Forma", quantity=30, min_stock=10),
)

PERSONS: tuple[Person, ...] = (
    Person("Can Kaya", "SPORCU", "U19"),
    Person("Elif Şahin", "SPORCU", "Kadın A Takımı"),
    Person("Mert Aydın", "SPORCU", "U17"),
    Person("Deniz Koç", "PERSONEL", "Antrenör"),
    Person("Ece Yurt", "PERSONEL", "Malzemeci"),
)

FACILITIES: tuple[Facility, ...] = (
    Facility("Ana Saha", "Futbol Sahası", "Doğal Çim", 22),
    Facility("Yan Saha", "Futbol Sahası", "Sentetik Çim", 14),
    Facility("Spor Salonu", "Kapalı Salon", "Parke", 30),
)

PLANS: tuple[Plan, ...] = (
    Plan("Ana Saha", "BICME", period_days=7, last_done_days_ago=5),  # due in 2 days
    Plan("Ana Saha", "HAVALANDIRMA", period_days=30, last_done_days_ago=32),  # 2 days overdue
    Plan("Yan Saha", "SULAMA", period_days=3, last_done_days_ago=1),  # due in 2 days
)

LOANS: tuple[Loan, ...] = (
    Loan("Can Kaya", "Futbol Topu", 2, issued_days_ago=3, due_in_days=27),
    Loan("Elif Şahin", "Kaleci Eldiveni", 1, issued_days_ago=40, due_in_days=-10),  # overdue
    Loan("Mert Aydın", "Antrenman Yeleği", 5, issued_days_ago=10, due_in_days=20),
    Loan("Deniz Koç", "Huni Seti", 4, issued_days_ago=2, due_in_days=28),
)
