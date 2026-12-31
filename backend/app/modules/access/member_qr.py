"""The member's rotating QR (QR Oluştur): signed, valid for 30 seconds, never stored.

`U.<user id>.<session version>.<expiry>.<signature>`: much shorter than a JWT, so the QR has large
modules that a laptop webcam reads easily. The signature is an HMAC over a text that starts with its
own purpose, so it can never be mistaken for (or made from) a session token.
"""

import hmac
from dataclasses import dataclass
from datetime import UTC
from hashlib import sha256

from app.core.config import get_settings
from app.core.time import utc_now

PREFIX = "U."
LIFETIME_SECONDS = 30


@dataclass(frozen=True)
class MemberQr:
    user_id: int
    session_version: int
    expired: bool


def _now() -> int:
    return int(utc_now().replace(tzinfo=UTC).timestamp())


def _signature(payload: str) -> str:
    key = get_settings().jwt_secret.get_secret_value().encode()
    return hmac.new(key, f"stets-member-qr:{payload}".encode(), sha256).hexdigest()[:32]


def create(user_id: int, session_version: int) -> str:
    payload = f"{PREFIX}{user_id}.{session_version}.{_now() + LIFETIME_SECONDS}"
    return f"{payload}.{_signature(payload)}"


def read(code: str) -> MemberQr | None:
    """The content of a code this system signed; None for anything else."""
    payload, _, signature = code.rpartition(".")
    if not hmac.compare_digest(signature.encode(), _signature(payload).encode()):
        return None
    _, user_id, session_version, expires_at = payload.split(".")
    return MemberQr(int(user_id), int(session_version), expired=_now() >= int(expires_at))
