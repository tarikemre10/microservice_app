"""Auth servisinin HTTP uçları: kayıt, giriş, profil ve gateway doğrulaması (ForwardAuth)."""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Response, status
from fastapi.security import OAuth2PasswordRequestForm
from fd_common import get_session
from fd_common.messaging import publish_event
from fd_common.security import USER_ID_HEADER, USER_ROLE_HEADER, CurrentUserDep, Role
from pydantic import BaseModel, EmailStr, Field, StringConstraints
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from auth_service.config import settings
from auth_service.models import User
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
router = APIRouter(tags=["auth"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]


# Baştaki/sondaki boşluklar kırpılır; yalnızca boşluktan oluşan ad 422 alır.
FullName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: FullName
    role: Role


class UserOut(BaseModel):
    id: str
    email: str
    full_name: str
    role: Role


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


def _to_out(user: User) -> UserOut:
    return UserOut(id=user.id, email=user.email, full_name=user.full_name, role=Role(user.role))


@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register(body: RegisterRequest, session: SessionDep) -> UserOut:
    """Kullanıcı oluşturur ve aynı transaction'da `UserRegistered` event'ini outbox'a yazar."""
    email = body.email.lower()
    if await session.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Bu e-posta zaten kayıtlı.")

    user = User(
        email=email,
        password_hash=hash_password(body.password),
        full_name=body.full_name,
        role=body.role.value,
    )
    session.add(user)
    try:
        # Aynı e-postayla eşzamanlı iki kayıt: üstteki kontrolü ikisi de geçer, unique kısıtı
        # INSERT'te (flush) ya da commit'te yakalar. İkisi de try içinde olmalı, yoksa 500 olur.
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
        raise HTTPException(status.HTTP_409_CONFLICT, "Bu e-posta zaten kayıtlı.") from exc
    logger.info("user registered", extra={"user_id": user.id, "role": user.role})
    return _to_out(user)


@router.post("/login")
async def login(
    form: Annotated[OAuth2PasswordRequestForm, Depends()], session: SessionDep
) -> Token:
    """OAuth2 password akışı: `username` alanı e-postadır."""
    user = await session.scalar(select(User).where(User.email == form.username.lower()))
    # Kullanıcı yoksa da hash doğrulaması yap: yanıt süresi e-postanın varlığını ele vermesin.
    valid = verify_password(form.password, user.password_hash if user else DUMMY_HASH)
    if user is None or not valid:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "E-posta veya parola hatalı.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = create_access_token(
        user.id, Role(user.role), settings.JWT_SECRET, settings.ACCESS_TOKEN_EXPIRE_MINUTES
    )
    return Token(access_token=token)


@router.get("/me")
async def me(current: CurrentUserDep, session: SessionDep) -> UserOut:
    user = await session.get(User, current.id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Kullanıcı bulunamadı.")
    return _to_out(user)


@router.get("/verify", include_in_schema=False)
async def verify(
    response: Response,
    authorization: Annotated[str | None, Header()] = None,
) -> None:
    """Traefik ForwardAuth ucu. DB'ye gitmez; her istekte çağrıldığı için hızlı olmalı.

    - Token yok → 200, header eklenmez (anonim istek; korumalı uçları servis reddeder).
    - Token geçerli → 200 + X-User-Id / X-User-Role (Traefik bunları isteğe ekler).
    - Token geçersiz / süresi dolmuş → 401 (istek servise hiç ulaşmaz).
    """
    if not authorization:
        return
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Geçersiz Authorization header'ı.")
    try:
        user = decode_token(token.strip(), settings.JWT_SECRET)
    except InvalidTokenError as exc:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Geçersiz ya da süresi dolmuş token.",
            headers={"WWW-Authenticate": 'Bearer error="invalid_token"'},
        ) from exc
    response.headers[USER_ID_HEADER] = user.id
    response.headers[USER_ROLE_HEADER] = user.role.value
