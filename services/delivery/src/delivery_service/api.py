"""HTTP endpoints of Delivery: the courier screen. Courier role only."""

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
    # Domain rule: the order is not ready, or the step is out of order.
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
    """An available, idle courier immediately gets the oldest waiting delivery."""
    try:
        result = await service.set_availability(session, user.id, body.available)
    except _ERRORS as exc:
        _to_http(exc)
    return CourierOut.from_model(*result)


@router.get("/deliveries/mine")
async def my_deliveries(user: CourierDep, session: SessionDep) -> list[DeliveryOut]:
    """The courier's active delivery (if any) and history, newest assignment first."""
    return [DeliveryOut.from_model(d) for d in await service.my_deliveries(session, user.id)]


@router.post("/deliveries/{delivery_id}/pickup")
async def pick_up(delivery_id: str, user: CourierDep, session: SessionDep) -> DeliveryOut:
    try:
        return DeliveryOut.from_model(await service.pick_up(session, user.id, delivery_id))
    except _ERRORS as exc:
        _to_http(exc)


@router.post("/deliveries/{delivery_id}/deliver")
async def deliver(delivery_id: str, user: CourierDep, session: SessionDep) -> DeliveryOut:
    """After delivery the courier is idle and, if available, gets the next waiting delivery."""
    try:
        return DeliveryOut.from_model(await service.deliver(session, user.id, delivery_id))
    except _ERRORS as exc:
        _to_http(exc)


@router.post("/deliveries/{delivery_id}/release")
async def release(delivery_id: str, user: CourierDep, session: SessionDep) -> CourierOut:
    """Gives the delivery back before pickup; the courier goes on a break."""
    try:
        return CourierOut.from_model(*await service.release(session, user.id, delivery_id))
    except _ERRORS as exc:
        _to_http(exc)
