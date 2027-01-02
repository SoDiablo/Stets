"""#189: member photo: what is accepted, who sees it, and that it really goes away."""

import json
from base64 import b64decode
from datetime import datetime
from io import BytesIO

import pytest
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.models import AuditLog, RoleName, User
from app.core.time import frozen_time
from app.modules.users import service as users
from app.modules.users.models import MemberPhoto
from app.modules.users.photo import MAX_BYTES, NO_CONSENT, NOT_A_PHOTO, TOO_LARGE
from app.modules.users.schemas import MemberCreate
from tests.clients import ApiClient
from tests.factories import make_erasure_request, make_member, make_user

MINE = "/api/v1/me/photo"
AGREED = {"consent": "true"}
GPS = 0x8825


def picture(kind: str = "JPEG", size: tuple[int, int] = (800, 400), color="red", **save) -> bytes:
    out = BytesIO()
    Image.new("RGB", size, color).save(out, kind, **save)
    return out.getvalue()


def url(user: User) -> str:
    return f"/api/v1/members/{user.user_id}/photo"


def error_of(response) -> str:
    assert response.status_code == 400, response.text
    return response.json()["error"]["message"]


def actions(session: Session, user: User) -> list[tuple]:
    rows = session.scalars(select(AuditLog).order_by(AuditLog.audit_id))
    return [
        (row.action, row.user_id, row.details)
        for row in rows
        if row.entity_type == "user" and row.entity_id == user.user_id
    ]


@pytest.mark.parametrize("kind", ["JPEG", "PNG", "WEBP"])
def test_a_photo_becomes_a_small_jpeg(client_as, kind: str):
    client = client_as(RoleName.UYE)
    assert client.get(MINE).status_code == 204

    # The header is not trusted: the type comes from the content.
    saved = client.post(
        MINE, params=AGREED, content=picture(kind), headers={"Content-Type": "text/plain"}
    )

    assert saved.status_code == 204, saved.text
    response = client.get(MINE)
    assert response.headers["content-type"] == "image/jpeg"
    assert response.headers["cache-control"] == "private, no-store"
    with Image.open(BytesIO(response.content)) as image:
        assert (image.format, image.size) == ("JPEG", (320, 160))


def test_all_metadata_is_removed_and_the_picture_stays_upright(client_as):
    client = client_as(RoleName.UYE)
    exif = Image.Exif()
    exif[0x010F] = "GizliTelefon"
    exif[0x0112] = 6  # taken with the phone on its side
    exif.get_ifd(GPS).update({1: "N", 2: (40.0, 46.0, 0.0)})
    content = picture(exif=exif, comment=b"GizliYorum")
    with Image.open(BytesIO(content)) as image:
        assert image.getexif().get_ifd(GPS)

    client.post(MINE, params=AGREED, content=content)

    stored = client.get(MINE).content
    assert b"Gizli" not in stored
    with Image.open(BytesIO(stored)) as image:
        assert dict(image.getexif()) == {}
        assert not {"exif", "comment", "icc_profile", "xmp"} & set(image.info)
        assert image.size == (160, 320)


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (b"", NOT_A_PHOTO),
        (b"<svg onload='alert(1)'/>", NOT_A_PHOTO),
        (picture("GIF"), NOT_A_PHOTO),
        (picture()[:300], NOT_A_PHOTO),
        (picture("PNG", (10_000, 6_000)), NOT_A_PHOTO),
        (picture() + b"0" * MAX_BYTES, TOO_LARGE),
    ],
    ids=["empty", "svg", "gif", "cut-off", "too-many-pixels", "too-large"],
)
def test_other_files_are_refused(client_as, db_session: Session, content: bytes, message: str):
    client = client_as(RoleName.UYE)

    response = client.post(
        MINE, params=AGREED, content=content, headers={"Content-Type": "image/jpeg"}
    )

    assert error_of(response) == message
    assert db_session.get(MemberPhoto, client.user.user_id) is None


@pytest.mark.parametrize("role", list(RoleName))
def test_yonetici_and_teknik_manage_every_members_photo(client_as, db_session: Session, role):
    """Depo never sees one; a member has no way to name another member at all."""
    member = make_member(db_session)
    client = client_as(role)
    calls = [
        client.post(url(member), params=AGREED, content=picture()),
        client.get(url(member)),
        client.post(f"{url(member)}/remove"),
        client.get(url(member)),
    ]

    allowed = role in (RoleName.YONETICI, RoleName.TEKNIK_PERSONEL)
    assert [call.status_code for call in calls] == ([204, 200, 204, 204] if allowed else [403] * 4)
    if allowed:
        assert calls[1].headers["cache-control"] == "private, no-store"
        staff = make_user(db_session, RoleName.DEPO_SORUMLUSU)
        assert client.get(url(staff)).status_code == 404
        assert client.post(url(staff), params=AGREED, content=picture()).status_code == 404
    if role != RoleName.UYE:
        assert client.get(MINE).status_code == 403


def test_a_member_sees_only_the_own_photo(client_as, db_session: Session):
    first, second = client_as(RoleName.UYE), client_as(RoleName.UYE)
    first.post(MINE, params=AGREED, content=picture())

    assert first.get(MINE).status_code == 200
    assert second.get(MINE).status_code == 204
    assert second.get(url(first.user)).status_code == 403
    second.post(f"{MINE}/remove")
    assert first.get(MINE).status_code == 200


def test_every_change_is_audited_without_the_picture(client_as, db_session: Session):
    client = client_as(RoleName.UYE)
    for path in (MINE, MINE, f"{MINE}/remove", f"{MINE}/remove"):
        assert client.post(path, params=AGREED, content=picture()).status_code == 204

    who, given = client.user.user_id, {"consent": "Üye kendisi onay verdi"}
    assert actions(db_session, client.user) == [
        ("MEMBER_PHOTO_ADDED", who, given),
        ("MEMBER_PHOTO_CHANGED", who, given),
        ("MEMBER_PHOTO_REMOVED", who, None),
    ]


@pytest.mark.parametrize("params", [{}, {"consent": "false"}])
def test_no_photo_without_consent(client_as, db_session: Session, params: dict):
    client, member = client_as(RoleName.TEKNIK_PERSONEL), client_as(RoleName.UYE)

    for response in (
        member.post(MINE, params=params, content=picture()),
        client.post(url(member.user), params=params, content=picture()),
    ):
        assert error_of(response) == NO_CONSENT
    assert db_session.scalars(select(MemberPhoto)).all() == []
    assert actions(db_session, member.user) == []


def test_the_consent_names_who_and_when_and_goes_with_the_photo(client_as, db_session: Session):
    member, teknik = client_as(RoleName.UYE), client_as(RoleName.TEKNIK_PERSONEL)
    first, second = datetime(2027, 1, 2, 9), datetime(2027, 1, 2, 10)

    def consent() -> tuple:
        row = db_session.get(MemberPhoto, member.user.user_id)
        return row.consent_by, row.consent_at

    with frozen_time(first):
        users.set_photo(db_session, member.user, member.user.user_id, picture(), consent=True)
    assert consent() == (member.user.user_id, first)

    # Another picture needs its own consent.
    with frozen_time(second):
        users.set_photo(db_session, teknik.user, member.user.user_id, picture(), consent=True)
    assert consent() == (teknik.user.user_id, second)
    assert actions(db_session, member.user)[-1] == (
        "MEMBER_PHOTO_CHANGED",
        teknik.user.user_id,
        {"consent": "Üyenin onayını personel doğruladı"},
    )

    assert member.post(f"{MINE}/remove").status_code == 204
    assert db_session.scalars(select(MemberPhoto)).all() == []


def test_the_download_includes_the_photo(client_as):
    client = client_as(RoleName.UYE)
    export = "/api/v1/me/data/export?format="
    assert json.loads(client.get(f"{export}json").content)["profile"]["photo"] is None
    without = client.get(f"{export}pdf").content
    client.post(MINE, params=AGREED, content=picture())

    profile = json.loads(client.get(f"{export}json").content)["profile"]
    data = profile["photo"]

    assert profile["photo_consent_at"] is not None
    assert b64decode(data.removeprefix("data:image/jpeg;base64,")) == client.get(MINE).content
    assert b"/Subtype /Image" not in without
    assert b"/Subtype /Image" in client.get(f"{export}pdf").content


def test_anonymization_removes_the_photo(yonetici_client: ApiClient, db_session: Session):
    member = make_member(db_session)
    users.set_photo(db_session, member, member.user_id, picture(), consent=True)
    request = make_erasure_request(db_session, member_user_id=member.user_id)

    approved = yonetici_client.post(
        f"/api/v1/privacy/erasure-requests/{request.request_id}/approve", json={}
    )

    assert approved.status_code == 200, approved.text
    assert db_session.scalars(select(MemberPhoto)).all() == []
    assert yonetici_client.get(url(member)).status_code == 204
    assert yonetici_client.post(url(member), params=AGREED, content=picture()).status_code == 409


def test_an_unused_member_is_deleted_with_the_photo(
    yonetici_client: ApiClient, db_session: Session
):
    staff = yonetici_client.user
    member = users.create_member(
        db_session,
        staff,
        MemberCreate(
            full_name="Yanlış Kayıt",
            email="yanlis@test.local",
            phone="0532 111 22 33",
            password="Uye-Parola-2026",
        ),
    )
    other = make_member(db_session)
    for user in (member, member, other):
        users.set_photo(db_session, staff, user.user_id, picture(), consent=True)
    user_id = member.user_id

    assert yonetici_client.delete(f"/api/v1/records/users/{user_id}").status_code == 204

    assert db_session.scalars(select(MemberPhoto.user_id)).all() == [other.user_id]


def test_a_new_notice_version_asks_every_member_again(client_as, db_session: Session):
    client = client_as(user=make_member(db_session, privacy_notice_version="1.0"))

    assert client.get("/api/v1/privacy/notice").json()["version"] == "1.1"
    assert client.get("/api/v1/auth/me").json()["privacy_notice_required"] is True
