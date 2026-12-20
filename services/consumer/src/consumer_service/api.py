"""Consumer servisinin HTTP uçları."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fd_common import get_session
from fd_common.security import CurrentUser, Role, require_roles
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from consumer_service.models import Consumer

router = APIRouter(tags=["consumers"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]
CustomerDep = Annotated[CurrentUser, Depends(require_roles(Role.CUSTOMER))]


class ConsumerOut(BaseModel):
    id: str
    name: str
    email: str
    active: bool


@router.get("/me")
async def me(user: CustomerDep, session: SessionDep) -> ConsumerOut:
    profile = await session.get(Consumer, user.id)
    if profile is None:
        # Kayıttan hemen sonra UserRegistered henüz işlenmemiş olabilir (eventual consistency).
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Müşteri profili henüz oluşmadı.")
    return ConsumerOut(id=profile.id, name=profile.name, email=profile.email, active=profile.active)
