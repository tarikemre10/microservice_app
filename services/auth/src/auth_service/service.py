"""Auth servisinin iş akışları: kayıt, giriş, profil ve token doğrulama (ForwardAuth).

HTTP bilmez. Parola hash'i ve JWT security.py'dedir; burada akışlar kurulur. Kayıt
`UserRegistered` event'ini aynı transaction'da outbox'a yazar.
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
    """E-posta ya da parola hatalı."""


class MalformedAuthorization(ServiceError):
    """Authorization header'ı `Bearer <token>` biçiminde değil."""


class InvalidToken(ServiceError):
    """Token'ın imzası geçersiz ya da süresi dolmuş."""


async def register(session: AsyncSession, data: RegisterRequest) -> User:
    """Kullanıcı oluşturur ve aynı transaction'da `UserRegistered` event'ini outbox'a yazar."""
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
        # Aynı e-postayla eşzamanlı iki kayıt: üstteki kontrolü ikisi de geçer, unique kısıtı
        # INSERT'te (flush) ya da commit'te yakalar. İkisi de try içinde olmalı.
        await session.flush()  # id'yi üret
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
    """Bilgiler doğruysa access token döner."""
    user = await session.scalar(select(User).where(User.email == email.lower()))
    # Kullanıcı yoksa da hash doğrulaması yap: yanıt süresi e-postanın varlığını ele vermesin.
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
    """Gateway doğrulaması. DB'ye gitmez; her istekte çağrıldığı için hızlı olmalı.

    Header yoksa None (anonim istek), geçerli token'da kullanıcı; aksi halde hata.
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
