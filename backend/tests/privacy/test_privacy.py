"""KVKK (#178): notice, own data, erasure requests, masked phones."""

import json
from datetime import timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import AuditAction
from app.core.models import AuditLog, RoleName, User
from app.core.phone import mask_phone
from app.core.privacy import NOTICE_VERSION
from app.core.time import utc_now
from app.modules.assignments.models import AssignmentStatus, Person, PersonType
from app.modules.notifications.models import Notification
from app.modules.privacy.models import ErasureRequest, ErasureStatus
from app.modules.reservations.models import Reservation, ReservationStatus
from app.modules.subscriptions.models import Subscription, SubscriptionStatus, SubscriptionType
from tests.clients import ApiClient
from tests.factories import (
    TEST_PASSWORD,
    make_access_log,
    make_assignment,
    make_audit_log,
    make_erasure_request,
    make_member,
    make_payment,
    make_person,
    make_reservation,
    make_subscription,
    make_user,
)

NOTICE = "/api/v1/privacy/notice"
REQUESTS = "/api/v1/privacy/erasure-requests"
MY_REQUESTS = "/api/v1/me/erasure-requests"
NAME, EMAIL, PHONE = "Elif Şahin", "elif@test.local", "0532 111 22 12"


@pytest.fixture
def member(db_session: Session) -> User:
    person = make_person(db_session, full_name=NAME, phone=PHONE, person_type=PersonType.UYE)
    return make_member(db_session, person, full_name=NAME, email=EMAIL, phone=PHONE)


# --- Notice ------------------------------------------------------------------------------------


def test_the_notice_is_public_and_only_yonetici_edits_the_controller(
    client: ApiClient, client_as, yonetici_client: ApiClient
):
    assert client.get(NOTICE).json()["version"] == NOTICE_VERSION
    body = {
        "controller_name": " Kocaeli Spor Tesisi ",
        "controller_address": "İzmit",
        "controller_email": "kvkk@tesis.example",
    }
    for role in (RoleName.DEPO_SORUMLUSU, RoleName.TEKNIK_PERSONEL):
        assert client_as(role).patch("/api/v1/privacy/settings", json=body).status_code == 403

    for _ in range(2):  # the second save changes the saved row
        response = yonetici_client.patch("/api/v1/privacy/settings", json=body)
        assert response.status_code == 200, response.text

    assert client.get(NOTICE).json() == {
        "version": NOTICE_VERSION,
        **body,
        "controller_name": "Kocaeli Spor Tesisi",
    }
    wrong = {**body, "controller_email": "yok"}
    assert yonetici_client.patch("/api/v1/privacy/settings", json=wrong).status_code == 400


def test_a_member_confirms_the_notice_once_per_version(
    client_as, db_session: Session, member: User
):
    client = client_as(user=member)
    assert client.get("/api/v1/auth/me").json()["privacy_notice_required"] is True
    old = client.post("/api/v1/me/privacy-notice", json={"version": "0.1"})
    assert old.status_code == 400

    response = client.post("/api/v1/me/privacy-notice", json={"version": NOTICE_VERSION})

    assert response.status_code == 204
    assert client.get("/api/v1/auth/me").json()["privacy_notice_required"] is False
    assert member.privacy_notice_at is not None
    member.privacy_notice_version = "0.9"  # the text changed since
    db_session.flush()
    assert client.get("/api/v1/auth/me").json()["privacy_notice_required"] is True


def test_staff_are_never_asked(depo_client: ApiClient):
    assert depo_client.get("/api/v1/auth/me").json()["privacy_notice_required"] is False


# --- Own data ----------------------------------------------------------------------------------


def test_the_download_holds_only_the_members_own_records(
    client_as, db_session: Session, member: User
):
    other = make_member(db_session, full_name="Başka Üye")
    for owner in (member, other):
        make_reservation(db_session, member=owner)
        make_access_log(db_session, owner)
        subscription = make_subscription(db_session, owner, price=1000)
        make_payment(db_session, subscription_id=subscription.subscription_id)
        make_assignment(db_session, person=db_session.get(Person, owner.person_id))
    client = client_as(user=member)

    as_json = client.get("/api/v1/me/data/export?format=json")
    as_pdf = client.get("/api/v1/me/data/export?format=pdf")

    data = json.loads(as_json.content)
    assert data["profile"]["email"] == EMAIL
    for section in ("reservations", "entries", "subscriptions", "payments", "assignments"):
        assert len(data[section]) == 1, section
    assert "Başka Üye" not in as_json.text
    assert "password" not in as_json.text
    assert as_pdf.content.startswith(b"%PDF")
    assert "verilerim-" in as_pdf.headers["content-disposition"]
    assert client.get("/api/v1/me/data/export?format=xml").status_code == 400


def test_one_waiting_request_at_a_time(
    client_as, yonetici_client: ApiClient, db_session: Session, member: User
):
    client = client_as(user=member)

    created = client.post(MY_REQUESTS, json={"reason": "  Taşındım  "})
    again = client.post(MY_REQUESTS, json={})

    assert created.status_code == 201, created.text
    assert created.json()["erasure_request"]["reason"] == "Taşındım"
    assert again.status_code == 409
    # The Yönetici is told, without the member's name in the text.
    told = db_session.scalars(
        select(Notification).where(Notification.user_id == yonetici_client.user.user_id)
    ).one()
    assert NAME not in told.message
    listed = yonetici_client.get(REQUESTS).json()["items"]
    assert [item["member_name"] for item in listed] == [NAME]


def test_only_yonetici_decides(client_as, db_session: Session, member: User):
    request = make_erasure_request(db_session, member_user_id=member.user_id)
    for client in (
        client_as(RoleName.DEPO_SORUMLUSU),
        client_as(RoleName.TEKNIK_PERSONEL),
        client_as(user=member),
    ):
        assert client.get(REQUESTS).status_code == 403
        for action in ("approve", "reject"):
            url = f"{REQUESTS}/{request.request_id}/{action}"
            assert client.post(url, json={"reason": "x"}).status_code == 403


def test_reject_needs_a_reason_and_tells_the_member(
    yonetici_client: ApiClient, db_session: Session, member: User
):
    request = make_erasure_request(db_session, member_user_id=member.user_id)
    url = f"{REQUESTS}/{request.request_id}/reject"

    assert yonetici_client.post(url, json={"reason": "  "}).status_code == 400
    response = yonetici_client.post(url, json={"reason": "Yasal saklama süresi"})

    assert response.json()["status"] == "REDDEDILDI"
    assert member.is_active
    assert member.full_name == NAME
    message = db_session.scalars(
        select(Notification.message).where(Notification.user_id == member.user_id)
    ).one()
    assert "Yasal saklama süresi" in message
    assert yonetici_client.post(url, json={"reason": "x"}).status_code == 409


# --- Anonymization -----------------------------------------------------------------------------


def approve(client: ApiClient, request: ErasureRequest):
    return client.post(f"{REQUESTS}/{request.request_id}/approve", json={})


def test_approve_anonymizes_and_keeps_the_history(
    yonetici_client: ApiClient, client: ApiClient, db_session: Session, member: User
):
    now = utc_now().replace(minute=0, second=0, microsecond=0)
    past = make_reservation(
        db_session,
        member=member,
        starts_at=now - timedelta(days=2),
        ends_at=now - timedelta(days=2) + timedelta(hours=1),
        status=ReservationStatus.TAMAMLANDI,
    )
    future = make_reservation(db_session, member=member)
    paid = make_subscription(
        db_session, member, price=1000, subscription_type=SubscriptionType.SINIRSIZ
    )
    payment = make_payment(db_session, subscription_id=paid.subscription_id)
    depo = make_user(db_session, RoleName.DEPO_SORUMLUSU)
    about = Notification(
        user_id=depo.user_id,
        title="Yeni ekipman talebi",
        message=f"{NAME}, Saha 1: ekipman talebi incelemenizi bekliyor.",
        entity_type="reservation",
        entity_id=future.reservation_id,
        created_at=utc_now(),
    )
    db_session.add(about)
    request = make_erasure_request(db_session, member_user_id=member.user_id)

    response = approve(yonetici_client, request)

    assert response.status_code == 200, response.text
    db_session.expire_all()
    new_name = f"Silinmiş Üye #{member.user_id}"
    assert response.json()["member_name"] == new_name
    assert (member.full_name, member.phone, member.is_active) == (new_name, None, False)
    assert member.email == f"silinmis-{member.user_id}@anonim.invalid"
    assert member.anonymized_at is not None
    person = db_session.get(Person, member.person_id)
    assert (person.full_name, person.phone, person.is_active) == (new_name, None, False)
    assert db_session.get(Subscription, paid.subscription_id).status == SubscriptionStatus.KAPANDI
    assert db_session.get(Reservation, future.reservation_id).status == ReservationStatus.IPTAL
    assert db_session.get(Reservation, past.reservation_id).status == ReservationStatus.TAMAMLANDI
    assert payment.amount == 100
    assert about.message == f"{new_name}, Saha 1: ekipman talebi incelemenizi bekliyor."
    titles = db_session.scalars(
        select(Notification.title).where(Notification.user_id == member.user_id)
    ).all()
    assert "Verileriniz anonimleştirildi" in titles
    for email in (EMAIL, member.email):
        login = client.post("/api/v1/auth/login", json={"email": email, "password": TEST_PASSWORD})
        assert login.status_code == 401
    assert request.status == ErasureStatus.ONAYLANDI
    assert approve(yonetici_client, request).status_code == 409


def test_the_audit_log_loses_only_name_email_and_phone(
    yonetici_client: ApiClient, db_session: Session, member: User
):
    staff = make_user(db_session, RoleName.TEKNIK_PERSONEL)
    other = make_member(db_session, full_name=NAME)  # same name, another person
    subscription = make_subscription(db_session, member)

    def entry(user: User | None, action: AuditAction, entity: str, entity_id, details) -> AuditLog:
        return make_audit_log(
            db_session,
            user,
            action=action,
            entity_type=entity,
            entity_id=entity_id,
            details=details,
            ip_address="10.0.0.7",
        )

    created = entry(
        staff,
        AuditAction.USER_CREATED,
        "user",
        member.user_id,
        {"email": EMAIL, "role": "UYE", "person_id": member.person_id, "existing_person": False},
    )
    updated = entry(
        staff,
        AuditAction.USER_UPDATED,
        "user",
        member.user_id,
        {"full_name": {"old": "Elif Kaya", "new": NAME}, "phone": {"old": None, "new": PHONE}},
    )
    priced = entry(
        staff,
        AuditAction.SUBSCRIPTION_PRICE_CHANGED,
        "subscription",
        subscription.subscription_id,
        {"member": NAME, "price": {"old": "1000.00", "new": "900.00"}, "reason": "Öğrenci"},
    )
    login = entry(member, AuditAction.LOGIN_SUCCESS, "user", member.user_id, None)
    kept = entry(staff, AuditAction.USER_UPDATED, "user", other.user_id, {"full_name": NAME})
    rows = (created, updated, priced, login, kept)
    before = {
        row.audit_id: (row.user_id, row.action, row.entity_id, row.ip_address, row.created_at)
        for row in rows
    }
    request = make_erasure_request(db_session, member_user_id=member.user_id)

    assert approve(yonetici_client, request).status_code == 200

    db_session.expire_all()
    new_name = f"Silinmiş Üye #{member.user_id}"
    assert created.details == {
        "email": "",
        "role": "UYE",
        "person_id": member.person_id,
        "existing_person": False,
    }
    assert updated.details == {
        "full_name": {"old": new_name, "new": new_name},
        "phone": {"old": None, "new": ""},
    }
    assert priced.details == {
        "member": new_name,
        "price": {"old": "1000.00", "new": "900.00"},
        "reason": "Öğrenci",
    }
    assert login.details is None
    assert kept.details == {"full_name": NAME}
    assert {
        row.audit_id: (row.user_id, row.action, row.entity_id, row.ip_address, row.created_at)
        for row in rows
    } == before
    done = db_session.scalars(
        select(AuditLog).where(AuditLog.action == AuditAction.USER_ANONYMIZED)
    ).one()
    assert (done.user_id, done.entity_id) == (yonetici_client.user.user_id, member.user_id)
    # created, updated, priced and the closing of the subscription written by this request
    assert done.details["anonymized_audit_rows"] == 4
    assert done.created_at is not None


def test_open_zimmet_blocks_the_approval_and_nothing_changes(
    yonetici_client: ApiClient, db_session: Session, member: User
):
    subscription = make_subscription(db_session, member)
    make_assignment(
        db_session,
        person=db_session.get(Person, member.person_id),
        status=AssignmentStatus.ACIK,
    )
    request = make_erasure_request(db_session, member_user_id=member.user_id)
    db_session.commit()

    response = approve(yonetici_client, request)

    assert response.status_code == 409
    assert "açık zimmeti" in response.json()["error"]["message"]
    db_session.expire_all()
    assert member.full_name == NAME
    assert subscription.status == SubscriptionStatus.AKTIF
    assert request.status == ErasureStatus.BEKLIYOR


def test_an_anonymized_account_cannot_be_changed_again(
    yonetici_client: ApiClient, depo_client: ApiClient, db_session: Session, member: User
):
    approve(yonetici_client, make_erasure_request(db_session, member_user_id=member.user_id))
    user_url, person_url = f"/api/v1/users/{member.user_id}", f"/api/v1/persons/{member.person_id}"

    for response in (
        yonetici_client.patch(f"{user_url}/status", json={"is_active": True}),
        yonetici_client.patch(user_url, json={"full_name": NAME}),
        yonetici_client.patch(
            f"/api/v1/members/{member.user_id}", json={"full_name": NAME, "phone": PHONE}
        ),
        depo_client.patch(f"{person_url}/status", json={"is_active": True}),
        depo_client.patch(person_url, json={"full_name": NAME, "phone": PHONE}),
    ):
        assert response.status_code == 409, response.text


# --- Masked phones -----------------------------------------------------------------------------


def test_mask_phone():
    assert mask_phone(PHONE) == "0532 *** ** 12"
    assert mask_phone("+4915123456789") == "+491 *** ** 89"
    assert mask_phone(None) is None


def test_depo_sees_member_phones_masked_except_on_an_open_zimmet(
    depo_client: ApiClient, yonetici_client: ApiClient, db_session: Session, member: User
):
    athlete = make_person(db_session, person_type=PersonType.SPORCU, phone="0533 000 00 00")
    person = db_session.get(Person, member.person_id)
    open_one = make_assignment(db_session, person=person)
    closed = make_assignment(
        db_session, person=person, status=AssignmentStatus.KAPANDI, returned_qty=1, quantity=1
    )
    masked = "0532 *** ** 12"

    def phones(client: ApiClient) -> dict[int, str]:
        items = client.get("/api/v1/persons").json()["items"]
        return {item["person_id"]: item["phone"] for item in items}

    assert phones(depo_client)[member.person_id] == masked
    assert phones(depo_client)[athlete.person_id] == "0533 000 00 00"
    assert phones(yonetici_client)[member.person_id] == PHONE

    history = depo_client.get(f"/api/v1/persons/{member.person_id}/assignments").json()
    assert history["person"]["phone"] == masked
    assert {item["person"]["phone"] for item in history["assignments"]} == {masked}
    listed = depo_client.get("/api/v1/assignments").json()["items"]
    assert {item["person"]["phone"] for item in listed} == {masked}
    detail = f"/api/v1/assignments/{open_one.assignment_id}"
    assert depo_client.get(detail).json()["person"]["phone"] == PHONE  # he may have to call
    assert (
        depo_client.get(f"/api/v1/assignments/{closed.assignment_id}").json()["person"]["phone"]
        == masked
    )
    assert person.phone == PHONE  # the record itself is unchanged


def test_a_member_who_issued_by_checking_in_has_no_full_phone_under_veren(
    depo_client: ApiClient, db_session: Session
):
    member = make_member(db_session, phone=PHONE)
    person = db_session.get(Person, member.person_id)
    assignment = make_assignment(db_session, person=person, issued_by=member)

    detail = depo_client.get(f"/api/v1/assignments/{assignment.assignment_id}").json()
    history = depo_client.get(f"/api/v1/persons/{member.person_id}/assignments").json()

    assert detail["issued_by"]["phone"] == mask_phone(PHONE)
    assert history["assignments"][0]["issued_by"]["phone"] == mask_phone(PHONE)
    assert detail["person"]["phone"] == person.phone  # the open zimmet
