"""Service-side identity: reads the user from the X-User-* headers set by the gateway.

Access token pattern: the gateway (Traefik ForwardAuth -> auth/verify) validates the token;
services never see the JWT. Traefik strips and rewrites these headers on every request, so
clients cannot forge them.
"""

from enum import StrEnum
from typing import Annotated

from fastapi import Depends, Header, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from pydantic import BaseModel

USER_ID_HEADER = "X-User-Id"
USER_ROLE_HEADER = "X-User-Role"


class Role(StrEnum):
    CUSTOMER = "customer"
    RESTAURANT = "restaurant"
    COURIER = "courier"


class CurrentUser(BaseModel):
    id: str
    role: Role


# Only for Swagger's "Authorize" button, which puts the token in the Authorization header. The
# gateway validates it; the token is not read here (auto_error=False).
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)


async def get_current_user(
    _token: Annotated[str | None, Depends(oauth2_scheme)],
    user_id: Annotated[str | None, Header(alias=USER_ID_HEADER, include_in_schema=False)] = None,
    role: Annotated[str | None, Header(alias=USER_ROLE_HEADER, include_in_schema=False)] = None,
) -> CurrentUser:
    """Returns the signed-in user; 401 without headers (anonymous request)."""
    if not user_id or not role:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Giriş yapılmamış.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        return CurrentUser(id=user_id, role=Role(role))
    except ValueError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Geçersiz kullanıcı bilgisi.") from exc


def require_roles(*roles: Role):
    """Returns the user if they have one of the given roles; otherwise 403."""

    async def dependency(
        user: Annotated[CurrentUser, Depends(get_current_user)],
    ) -> CurrentUser:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Bu işlem için yetkiniz yok.")
        return user

    return dependency


CurrentUserDep = Annotated[CurrentUser, Depends(get_current_user)]
