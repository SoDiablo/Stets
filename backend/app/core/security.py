"""Password hashing (NFR-04). JWT and session handling are added in M1-KUS-04."""

import bcrypt

# Team policy (proposal P-03, approved): bcrypt cost factor 12.
BCRYPT_ROUNDS = 12


def hash_password(password: str) -> str:
    """Return a bcrypt hash. bcrypt accepts at most 72 bytes and raises ValueError beyond that."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=BCRYPT_ROUNDS)).decode(
        "ascii"
    )


def verify_password(password: str, password_hash: str) -> bool:
    return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("ascii"))
