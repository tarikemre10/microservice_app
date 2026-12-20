"""Parola hash ve JWT. full-stack-fastapi-template'in core/security.py dosyasından uyarlandı."""

from datetime import UTC, datetime, timedelta

import jwt
from fd_common.security import CurrentUser, Role
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher

ALGORITHM = "HS256"

# argon2id, OWASP minimum parametreleri (19 MiB, 2 tur). Varsayılan 64 MiB, 192 MB'lık
# container sınırında eşzamanlı girişlerde belleği zorlardı.
password_hash = PasswordHash((Argon2Hasher(memory_cost=19 * 1024, time_cost=2, parallelism=1),))

# Kullanıcı yokken de hash doğrulaması yapılır; böylece yanıt süresinden e-postanın
# kayıtlı olup olmadığı anlaşılamaz.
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
    """Token'ı doğrular (imza + süre) ve içindeki kullanıcıyı döner."""
    try:
        payload = jwt.decode(token, secret, algorithms=[ALGORITHM], options={"require": ["exp"]})
        return CurrentUser(id=payload["sub"], role=Role(payload["role"]))
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise InvalidTokenError(str(exc)) from exc
