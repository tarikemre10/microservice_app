"""Delivery servisinin HTTP uçları: kurye ekranı (setCourierAvailability, findMyDeliveries,
noteDeliveryPickedUp, noteDeliveryDelivered). Yalnızca kurye rolü.

Yalnızca HTTP katmanıdır: isteği doğrular (schemas), iş akışını service.py'ye bırakır ve
servis/domain hatalarını HTTP status'una çevirir.
"""

from typing import Annotated, NoReturn

from fastapi import APIRouter, Depends, HTTPException, status
from fd_common import get_session
from fd_common.security import CurrentUser, Role, require_roles
from sqlalchemy.ext.asyncio import AsyncSession

from delivery_service import service
from delivery_service.domain import TicketNotReady, UnsupportedStateTransition
from delivery_service.schemas import AvailabilityIn, CourierOut, DeliveryOut

router = APIRouter(tags=["delivery"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]
CourierDep = Annotated[CurrentUser, Depends(require_roles(Role.COURIER))]

_ERRORS = (service.ServiceError, TicketNotReady, UnsupportedStateTransition)


def _to_http(exc: Exception) -> NoReturn:
    if isinstance(exc, service.ServiceError):
        raise HTTPException(status.HTTP_404_NOT_FOUND, exc.message) from exc
    # Domain kuralı: sipariş hazır değil ya da sıra dışı adım.
    raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc


@router.get("/couriers/me")
async def me(user: CourierDep, session: SessionDep) -> CourierOut:
    try:
        return CourierOut.from_model(*await service.get_courier(session, user.id))
    except _ERRORS as exc:
        _to_http(exc)


@router.put("/couriers/me/availability")
async def set_availability(
    body: AvailabilityIn, user: CourierDep, session: SessionDep
) -> CourierOut:
    """Müsait olan ve boştaki kuryeye bekleyen en eski teslimat hemen atanır."""
    try:
        result = await service.set_availability(session, user.id, body.available)
    except _ERRORS as exc:
        _to_http(exc)
    return CourierOut.from_model(*result)


@router.get("/deliveries/mine")
async def my_deliveries(user: CourierDep, session: SessionDep) -> list[DeliveryOut]:
    """Kuryenin aktif teslimatı (varsa) ve geçmişi; en yeni atanan önce."""
    return [DeliveryOut.from_model(d) for d in await service.my_deliveries(session, user.id)]


@router.post("/deliveries/{delivery_id}/pickup")
async def pick_up(delivery_id: str, user: CourierDep, session: SessionDep) -> DeliveryOut:
    try:
        return DeliveryOut.from_model(await service.pick_up(session, user.id, delivery_id))
    except _ERRORS as exc:
        _to_http(exc)


@router.post("/deliveries/{delivery_id}/deliver")
async def deliver(delivery_id: str, user: CourierDep, session: SessionDep) -> DeliveryOut:
    """Teslim edilince kurye boşa çıkar; müsaitse bekleyen teslimat hemen ona atanır."""
    try:
        return DeliveryOut.from_model(await service.deliver(session, user.id, delivery_id))
    except _ERRORS as exc:
        _to_http(exc)
