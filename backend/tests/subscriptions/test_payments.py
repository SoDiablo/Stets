"""[P3-L2] #126 — payment status: default, marking paid, roles, audit, rollback, dashboard count.

Real MySQL; every test runs in the rolled-back test transaction.
"""

from datetime import timedelta

import pytest
from sqlalchemy import select

from app.core.audit import AuditAction
from app.core.errors import ConflictError, NotFoundError
from app.core.models import AuditLog, RoleName
from app.core.time import today_local, utc_now
from app.modules.subscriptions import service, stats
from app.modules.subscriptions.models import PaymentStatus, Subscription, SubscriptionStatus
from app.modules.subscriptions.payments import service as payments
from tests.factories import make_member, make_subscription, make_user

MISSING_ID = 999_999_999


def url(subscription_id: int) -> str:
    return f"/api/v1/subscriptions/{subscription_id}/mark-paid"


def reload(db_session, subscription: Subscription) -> Subscription:
    db_session.expire_all()
    return db_session.get(Subscription, subscription.subscription_id)


def payment_audits(db_session, subscription_id: int) -> list[AuditLog]:
    return list(
        db_session.scalars(
            select(AuditLog).where(
                AuditLog.action == AuditAction.SUBSCRIPTION_PAYMENT_MARKED,
                AuditLog.entity_id == subscription_id,
            )
        )
    )


# --- Status -------------------------------------------------------------------------------------


def test_a_new_subscription_waits_for_payment(db_session):
    subscription = make_subscription(db_session)

    assert reload(db_session, subscription).payment_status == PaymentStatus.ODEME_BEKLENIYOR
    assert subscription.paid_at is None and subscription.paid_marked_by is None
    status = service.get_payment_status(db_session, subscription.subscription_id)
    assert status is PaymentStatus.ODEME_BEKLENIYOR


def test_the_status_of_a_paid_subscription_is_odendi(db_session):
    subscription = make_subscription(db_session, payment_status=PaymentStatus.ODENDI)

    status = service.get_payment_status(db_session, subscription.subscription_id)
    assert status is PaymentStatus.ODENDI


def test_the_status_of_a_missing_subscription_is_not_found(db_session):
    with pytest.raises(NotFoundError, match="Abonelik bulunamadı."):
        service.get_payment_status(db_session, MISSING_ID)


# --- Marking paid (service) ---------------------------------------------------------------------


def test_marking_paid_records_who_and_when_and_writes_the_audit(db_session):
    member = make_member(db_session, full_name="Deniz Kara")
    subscription = make_subscription(db_session, member)
    staff = make_user(db_session, RoleName.TEKNIK_PERSONEL)
    before = utc_now().replace(microsecond=0)

    payments.mark_paid(db_session, staff, subscription.subscription_id)

    saved = reload(db_session, subscription)
    assert saved.payment_status == PaymentStatus.ODENDI
    assert saved.paid_marked_by == staff.user_id
    assert before <= saved.paid_at <= utc_now() + timedelta(seconds=1)
    [entry] = payment_audits(db_session, subscription.subscription_id)
    assert (entry.user_id, entry.entity_type) == (staff.user_id, "subscription")
    assert entry.details == {"old": "ODEME_BEKLENIYOR", "new": "ODENDI", "member": "Deniz Kara"}


def test_marking_paid_twice_is_refused_and_keeps_the_first_record(db_session):
    subscription = make_subscription(db_session)
    first = make_user(db_session, RoleName.YONETICI)
    second = make_user(db_session, RoleName.TEKNIK_PERSONEL)
    payments.mark_paid(db_session, first, subscription.subscription_id)
    paid_at = reload(db_session, subscription).paid_at

    with pytest.raises(ConflictError, match="zaten alınmış"):
        payments.mark_paid(db_session, second, subscription.subscription_id)

    saved = reload(db_session, subscription)
    assert (saved.paid_marked_by, saved.paid_at) == (first.user_id, paid_at)
    assert len(payment_audits(db_session, subscription.subscription_id)) == 1


def test_marking_a_missing_subscription_paid_is_not_found(db_session):
    with pytest.raises(NotFoundError, match="Abonelik bulunamadı."):
        payments.mark_paid(db_session, make_user(db_session), MISSING_ID)


def test_a_closed_subscription_can_still_be_marked_paid(db_session):
    """A member may settle a closed period later; recording the cash is allowed (SORULAR S2)."""
    subscription = make_subscription(db_session, status=SubscriptionStatus.KAPANDI)

    payments.mark_paid(db_session, make_user(db_session), subscription.subscription_id)

    assert reload(db_session, subscription).payment_status == PaymentStatus.ODENDI


# --- API and roles ------------------------------------------------------------------------------


@pytest.mark.parametrize("role", [RoleName.YONETICI, RoleName.TEKNIK_PERSONEL])
def test_staff_mark_a_subscription_paid(client_as, db_session, role):
    subscription = make_subscription(db_session)
    client = client_as(role)

    response = client.post(url(subscription.subscription_id))

    assert response.status_code == 200
    body = response.json()
    assert body["subscription_id"] == subscription.subscription_id
    assert body["payment_status"] == "ODENDI"
    assert body["paid_marked_by"] == client.user.user_id
    assert body["paid_at"].endswith("Z")
    assert len(payment_audits(db_session, subscription.subscription_id)) == 1


@pytest.mark.parametrize("role", [RoleName.DEPO_SORUMLUSU, RoleName.UYE])
def test_depo_and_members_may_not_change_the_payment(client_as, db_session, role):
    subscription = make_subscription(db_session)

    response = client_as(role).post(url(subscription.subscription_id))

    assert response.status_code == 403
    assert reload(db_session, subscription).payment_status == PaymentStatus.ODEME_BEKLENIYOR
    assert payment_audits(db_session, subscription.subscription_id) == []


def test_a_member_may_not_mark_even_their_own_subscription_paid(client_as, db_session):
    member = make_member(db_session)
    subscription = make_subscription(db_session, member)

    response = client_as(user=member).post(url(subscription.subscription_id))

    assert response.status_code == 403
    assert reload(db_session, subscription).payment_status == PaymentStatus.ODEME_BEKLENIYOR


def test_anonymous_gets_401(client, db_session):
    subscription = make_subscription(db_session)

    assert client.post(url(subscription.subscription_id)).status_code == 401


def test_the_api_answers_404_and_409_in_turkish(yonetici_client, db_session):
    subscription = make_subscription(db_session)

    missing = yonetici_client.post(url(MISSING_ID))
    assert missing.status_code == 404
    assert missing.json()["error"]["message"] == "Abonelik bulunamadı."

    assert yonetici_client.post(url(subscription.subscription_id)).status_code == 200
    again = yonetici_client.post(url(subscription.subscription_id))
    assert again.status_code == 409
    assert again.json()["error"]["message"] == "Bu aboneliğin ödemesi zaten alınmış."


def test_the_audit_screen_lists_the_payment(yonetici_client, db_session):
    subscription = make_subscription(db_session)
    yonetici_client.post(url(subscription.subscription_id))

    body = yonetici_client.get(
        "/api/v1/audit-logs", params={"action": "SUBSCRIPTION_PAYMENT_MARKED"}
    ).json()

    assert [item["entity_id"] for item in body["items"]] == [subscription.subscription_id]


# --- Staff list and detail, member view (with P3-L1) -------------------------------------------


def test_the_staff_list_shows_and_filters_the_payment_status(yonetici_client, db_session):
    member = make_member(db_session, full_name="Ödeme Filtre Deneme")
    pending = make_subscription(db_session, member)
    paid = make_subscription(db_session, member)
    yonetici_client.post(url(paid.subscription_id))
    search = {"q": "Ödeme Filtre Deneme"}

    def listed(**params):
        body = yonetici_client.get("/api/v1/subscriptions", params=search | params).json()
        return {item["subscription_id"]: item for item in body["items"]}

    everything = listed()
    assert everything[pending.subscription_id]["payment_status"] == "ODEME_BEKLENIYOR"
    assert everything[pending.subscription_id]["paid_at"] is None
    assert everything[paid.subscription_id]["payment_status"] == "ODENDI"
    assert everything[paid.subscription_id]["paid_at"].endswith("Z")
    assert set(listed(payment_status="ODEME_BEKLENIYOR")) == {pending.subscription_id}
    assert set(listed(payment_status="ODENDI")) == {paid.subscription_id}
    bad = yonetici_client.get("/api/v1/subscriptions", params={"payment_status": "BORCLU"})
    assert bad.status_code == 400


def test_the_detail_names_who_marked_it_paid(client_as, db_session):
    subscription = make_subscription(db_session)
    teknik = client_as(RoleName.TEKNIK_PERSONEL, full_name="Zeynep Kasa")
    detail = f"/api/v1/subscriptions/{subscription.subscription_id}"

    before = teknik.get(detail).json()
    assert (before["payment_status"], before["paid_at"], before["paid_marked_by_name"]) == (
        "ODEME_BEKLENIYOR",
        None,
        None,
    )
    teknik.post(url(subscription.subscription_id))
    after = teknik.get(detail).json()
    assert (after["payment_status"], after["paid_marked_by_name"]) == ("ODENDI", "Zeynep Kasa")
    assert after["paid_at"].endswith("Z")


def test_the_member_sees_the_real_status_of_only_their_own_subscriptions(
    client_as, yonetici_client, db_session
):
    member = make_member(db_session)
    other = make_member(db_session)
    own = make_subscription(db_session, member)
    make_subscription(db_session, other)
    member_client = client_as(user=member)

    def mine():
        body = member_client.get("/api/v1/me/subscriptions").json()
        return {item["subscription_id"]: item["payment_status"] for item in body["subscriptions"]}

    assert mine() == {own.subscription_id: "ODEME_BEKLENIYOR"}
    yonetici_client.post(url(own.subscription_id))
    assert mine() == {own.subscription_id: "ODENDI"}
    assert member_client.get(f"/api/v1/subscriptions/{own.subscription_id}").status_code == 403


# --- Dashboard count ----------------------------------------------------------------------------


def test_the_pending_count_is_zero_without_subscriptions(db_session):
    assert db_session.scalar(select(Subscription.subscription_id).limit(1)) is None

    assert stats.count_payment_pending(db_session) == 0


def test_the_pending_count_includes_grace_and_future_but_not_paid_or_closed(db_session):
    baseline = stats.count_payment_pending(db_session)
    today = today_local()
    member = make_member(db_session)
    counted = [
        make_subscription(db_session, member),  # current
        make_subscription(  # ended yesterday, grace period running
            db_session, member, starts_on=today - timedelta(days=31), ends_on=today - timedelta(1)
        ),
        make_subscription(  # not started yet
            db_session, member, starts_on=today + timedelta(1), ends_on=today + timedelta(31)
        ),
    ]
    make_subscription(db_session, member, payment_status=PaymentStatus.ODENDI)
    make_subscription(db_session, member, status=SubscriptionStatus.KAPANDI)

    assert stats.count_payment_pending(db_session) == baseline + len(counted)

    payments.mark_paid(db_session, make_user(db_session), counted[0].subscription_id)
    assert stats.count_payment_pending(db_session) == baseline + len(counted) - 1


def test_the_dashboard_shows_the_real_pending_count(yonetici_client, client_as, db_session):
    baseline = stats.count_payment_pending(db_session)
    make_subscription(db_session)
    make_subscription(db_session)

    counts = yonetici_client.get("/api/v1/dashboard/summary").json()["role_counts"]
    assert counts["payment_pending"] == baseline + 2
    teknik = client_as(RoleName.TEKNIK_PERSONEL).get("/api/v1/dashboard/summary").json()
    assert teknik["role_counts"]["payment_pending"] == baseline + 2
    depo = client_as(RoleName.DEPO_SORUMLUSU).get("/api/v1/dashboard/summary").json()
    assert "payment_pending" not in depo["role_counts"]
