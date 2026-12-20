"""Servis tarafında kimlik: gateway'in geçtiği X-User-* header'larından kullanıcıyı okur.

Kitap: Access token deseni (s. 354). Token'ı gateway (Traefik ForwardAuth → auth/verify)
doğrular; servisler JWT görmez, yalnızca header'ları okur. Traefik bu header'ları her istekte
silip yeniden yazdığı için istemci tarafından sahtelenemezler.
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


# Yalnızca Swagger'daki "Authorize" butonu için: token'ı Authorization header'ına koyar.
# Doğrulamayı gateway yapar; burada token okunmaz (auto_error=False).
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)


async def get_current_user(
    _token: Annotated[str | None, Depends(oauth2_scheme)],
    user_id: Annotated[str | None, Header(alias=USER_ID_HEADER, include_in_schema=False)] = None,
    role: Annotated[str | None, Header(alias=USER_ROLE_HEADER, include_in_schema=False)] = None,
) -> CurrentUser:
    """Giriş yapmış kullanıcıyı döner; header yoksa (anonim istek) 401."""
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
    """Belirtilen rollerden birine sahip kullanıcıyı döner; değilse 403."""

    async def dependency(
        user: Annotated[CurrentUser, Depends(get_current_user)],
    ) -> CurrentUser:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Bu işlem için yetkiniz yok.")
        return user

    return dependency


CurrentUserDep = Annotated[CurrentUser, Depends(get_current_user)]
