"""Password hashing and JWT, adapted from full-stack-fastapi-template's core/security.py."""

from datetime import UTC, datetime, timedelta

import jwt
from fd_common.security import CurrentUser, Role
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher

ALGORITHM = "HS256"

# argon2id with OWASP minimum parameters (19 MiB, 2 passes). The default 64 MiB would strain the 192
# MB container limit under concurrent logins.
password_hash = PasswordHash((Argon2Hasher(memory_cost=19 * 1024, time_cost=2, parallelism=1),))

# Verify a hash even when the user does not exist, so response time does not reveal whether the
# email is registered.
DUMMY_HASH = password_hash.hash("dummy-password-for-timing")


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    return password_hash.verify(password, hashed)


def create_access_token(user_id: str, role: Role, secret: str, expires_minutes: int) -> str:
    expire = datetime.now(UTC) + timedelta(minutes=expires_minutes)
    payload = {"sub": user_id, "role": role.value, "exp": expire}
    return jwt.encode(payload, secret, algorithm=ALGORITHM)


class InvalidTokenError(Exception):
    pass


def decode_token(token: str, secret: str) -> CurrentUser:
    """Validates the token (signature + expiry) and returns its user."""
    try:
        payload = jwt.decode(token, secret, algorithms=[ALGORITHM], options={"require": ["exp"]})
        return CurrentUser(id=payload["sub"], role=Role(payload["role"]))
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise InvalidTokenError(str(exc)) from exc
