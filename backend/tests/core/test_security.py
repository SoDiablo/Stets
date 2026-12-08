"""Password hashing tests (NFR-04, team policy P-03: bcrypt cost 12)."""

from app.core.security import hash_password, verify_password


def test_hash_is_bcrypt_cost_12_and_not_plain_text():
    password_hash = hash_password("Gizli-Parola-1")

    assert password_hash.startswith("$2b$12$")
    assert "Gizli-Parola-1" not in password_hash


def test_verify_accepts_correct_and_rejects_wrong_password():
    password_hash = hash_password("Gizli-Parola-1")

    assert verify_password("Gizli-Parola-1", password_hash)
    assert not verify_password("gizli-parola-1", password_hash)


def test_same_password_gets_a_different_salt():
    assert hash_password("Gizli-Parola-1") != hash_password("Gizli-Parola-1")
