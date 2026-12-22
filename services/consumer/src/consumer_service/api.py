"""Consumer servisinin HTTP uçları. Yalnızca HTTP katmanıdır; iş akışı service.py'dedir."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fd_common import get_session
from fd_common.security import CurrentUser, Role, require_roles
from sqlalchemy.ext.asyncio import AsyncSession

from consumer_service import service
from consumer_service.schemas import ConsumerOut

router = APIRouter(tags=["consumers"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]
CustomerDep = Annotated[CurrentUser, Depends(require_roles(Role.CUSTOMER))]


@router.get("/me")
async def me(user: CustomerDep, session: SessionDep) -> ConsumerOut:
    try:
        return ConsumerOut.from_model(await service.get_profile(session, user.id))
    except service.NotFound as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, exc.message) from exc
