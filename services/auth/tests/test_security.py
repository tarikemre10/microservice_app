import jwt
import pytest
from auth_service.security import (
    ALGORITHM,
    InvalidTokenError,
    create_access_token,
    decode_token,
    hash_password,
    verify_password,
)
from fd_common.security import Role

SECRET = "unit-test-secret-0123456789abcdef"


def test_password_hash_roundtrip() -> None:
    hashed = hash_password("correct horse")
    assert hashed.startswith("$argon2id$")
    assert hashed != "correct horse"
    assert verify_password("correct horse", hashed)
    assert not verify_password("wrong", hashed)


def test_token_roundtrip() -> None:
    token = create_access_token("user-1", Role.COURIER, SECRET, expires_minutes=5)
    user = decode_token(token, SECRET)
    assert user.id == "user-1"
    assert user.role is Role.COURIER


def test_expired_token_is_rejected() -> None:
    token = create_access_token("user-1", Role.CUSTOMER, SECRET, expires_minutes=-1)
    with pytest.raises(InvalidTokenError):
        decode_token(token, SECRET)


def test_token_with_wrong_signature_is_rejected() -> None:
    token = create_access_token("user-1", Role.CUSTOMER, "another-secret-0123456789abcdefgh", 5)
    with pytest.raises(InvalidTokenError):
        decode_token(token, SECRET)


@pytest.mark.parametrize(
    "payload",
    [
        {"sub": "u", "role": "admin", "exp": 9999999999},  # bilinmeyen rol
        {"sub": "u", "exp": 9999999999},  # rol yok
        {"sub": "u", "role": "customer"},  # süre yok
    ],
)
def test_malformed_claims_are_rejected(payload: dict) -> None:
    with pytest.raises(InvalidTokenError):
        decode_token(jwt.encode(payload, SECRET, algorithm=ALGORITHM), SECRET)


def test_garbage_token_is_rejected() -> None:
    with pytest.raises(InvalidTokenError):
        decode_token("not-a-jwt", SECRET)
