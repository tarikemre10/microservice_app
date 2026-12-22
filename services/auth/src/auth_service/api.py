"""HTTP endpoints of Auth: register, login, profile and gateway verification (ForwardAuth)."""

from typing import Annotated, NoReturn

from fastapi import APIRouter, Depends, Header, HTTPException, Response, status
from fastapi.security import OAuth2PasswordRequestForm
from fd_common import get_session
from fd_common.security import USER_ID_HEADER, USER_ROLE_HEADER, CurrentUserDep
from sqlalchemy.ext.asyncio import AsyncSession

from auth_service import service
from auth_service.schemas import RegisterRequest, Token, UserOut

router = APIRouter(tags=["auth"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]

_STATUS: dict[type[service.ServiceError], int] = {
    service.NotFound: status.HTTP_404_NOT_FOUND,
    service.Conflict: status.HTTP_409_CONFLICT,
    service.InvalidCredentials: status.HTTP_401_UNAUTHORIZED,
    service.MalformedAuthorization: status.HTTP_401_UNAUTHORIZED,
    service.InvalidToken: status.HTTP_401_UNAUTHORIZED,
}
_HEADERS: dict[type[service.ServiceError], dict[str, str]] = {
    service.InvalidCredentials: {"WWW-Authenticate": "Bearer"},
    service.InvalidToken: {"WWW-Authenticate": 'Bearer error="invalid_token"'},
}


def _to_http(exc: service.ServiceError) -> NoReturn:
    kind = type(exc)
    raise HTTPException(_STATUS[kind], exc.message, headers=_HEADERS.get(kind)) from exc


@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register(body: RegisterRequest, session: SessionDep) -> UserOut:
    """Creates the user and writes `UserRegistered` to the outbox in the same transaction."""
    try:
        return UserOut.from_model(await service.register(session, body))
    except service.ServiceError as exc:
        _to_http(exc)


@router.post("/login")
async def login(
    form: Annotated[OAuth2PasswordRequestForm, Depends()], session: SessionDep
) -> Token:
    """OAuth2 password flow: the `username` field is the email."""
    try:
        return Token(access_token=await service.login(session, form.username, form.password))
    except service.ServiceError as exc:
        _to_http(exc)


@router.get("/me")
async def me(current: CurrentUserDep, session: SessionDep) -> UserOut:
    try:
        return UserOut.from_model(await service.get_user(session, current.id))
    except service.ServiceError as exc:
        _to_http(exc)


@router.get("/verify", include_in_schema=False)
async def verify(
    response: Response,
    authorization: Annotated[str | None, Header()] = None,
) -> None:
    """Traefik ForwardAuth endpoint.

    - No token -> 200 without headers (anonymous; services reject protected endpoints).
    - Valid token -> 200 + X-User-Id / X-User-Role (Traefik adds them to the request).
    - Invalid or expired token -> 401 (the request never reaches the service).
    """
    try:
        user = service.verify_authorization(authorization)
    except service.ServiceError as exc:
        _to_http(exc)
    if user is not None:
        response.headers[USER_ID_HEADER] = user.id
        response.headers[USER_ROLE_HEADER] = user.role.value
