"""Auth workflows: register, login, profile and token verification (ForwardAuth).

Password hashing and JWT live in security.py.
"""

import logging

from fd_common.messaging import publish_event
from fd_common.security import CurrentUser, Role
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from auth_service.config import settings
from auth_service.models import User
from auth_service.schemas import RegisterRequest
from auth_service.security import (
    DUMMY_HASH,
    InvalidTokenError,
    create_access_token,
    decode_token,
    hash_password,
    verify_password,
)

AUTH_EVENTS_TOPIC = "auth.events"
logger = logging.getLogger("auth")


class ServiceError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class NotFound(ServiceError):
    pass


class Conflict(ServiceError):
    pass


class InvalidCredentials(ServiceError):
    """Wrong email or password."""


class MalformedAuthorization(ServiceError):
    """The Authorization header is not `Bearer <token>`."""


class InvalidToken(ServiceError):
    """The token signature is invalid or it has expired."""


async def register(session: AsyncSession, data: RegisterRequest) -> User:
    """Creates the user and writes `UserRegistered` to the outbox in the same transaction."""
    email = data.email.lower()
    if await session.scalar(select(User.id).where(User.email == email)):
        raise Conflict("Bu e-posta zaten kayıtlı.")

    user = User(
        email=email,
        password_hash=hash_password(data.password),
        full_name=data.full_name,
        role=data.role.value,
    )
    session.add(user)
    try:
        # Two concurrent registrations with the same email both pass the check above; the unique
        # constraint fails on INSERT (flush) or on commit, so both must be inside the try.
        await session.flush()
        publish_event(
            session,
            AUTH_EVENTS_TOPIC,
            "UserRegistered",
            {"userId": user.id, "role": user.role, "name": user.full_name, "email": user.email},
            key=user.id,
        )
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise Conflict("Bu e-posta zaten kayıtlı.") from exc
    logger.info("user registered", extra={"user_id": user.id, "role": user.role})
    return user


async def login(session: AsyncSession, email: str, password: str) -> str:
    """Returns an access token if the credentials are correct."""
    user = await session.scalar(select(User).where(User.email == email.lower()))
    valid = verify_password(password, user.password_hash if user else DUMMY_HASH)
    if user is None or not valid:
        raise InvalidCredentials("E-posta veya parola hatalı.")
    return create_access_token(
        user.id, Role(user.role), settings.JWT_SECRET, settings.ACCESS_TOKEN_EXPIRE_MINUTES
    )


async def get_user(session: AsyncSession, user_id: str) -> User:
    user = await session.get(User, user_id)
    if user is None:
        raise NotFound("Kullanıcı bulunamadı.")
    return user


def verify_authorization(authorization: str | None) -> CurrentUser | None:
    """Gateway verification. Does not touch the DB; it runs on every request so it must be fast.

    None without a header (anonymous), the user for a valid token, otherwise an error.
    """
    if not authorization:
        return None
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise MalformedAuthorization("Geçersiz Authorization header'ı.")
    try:
        return decode_token(token.strip(), settings.JWT_SECRET)
    except InvalidTokenError as exc:
        raise InvalidToken("Geçersiz ya da süresi dolmuş token.") from exc
