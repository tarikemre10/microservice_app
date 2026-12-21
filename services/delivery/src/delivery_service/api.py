"""Delivery servisinin HTTP uçları: kurye ekranı (setCourierAvailability, findMyDeliveries,
noteDeliveryPickedUp, noteDeliveryDelivered). Yalnızca kurye rolü."""

import logging
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fd_common import get_session
from fd_common.security import CurrentUser, Role, require_roles
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from delivery_service.assignment import assign_waiting_delivery, lock_assignments, publish
from delivery_service.domain import DeliveryState, TicketNotReady, UnsupportedStateTransition
from delivery_service.models import Courier, Delivery

logger = logging.getLogger("delivery")
router = APIRouter(tags=["delivery"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]
CourierDep = Annotated[CurrentUser, Depends(require_roles(Role.COURIER))]


# --------------------------------------------------------------------------- şemalar


class AvailabilityIn(BaseModel):
    available: bool


class DeliveryOut(BaseModel):
    id: str
    order_id: str
    state: DeliveryState
    restaurant_name: str | None
    pickup_address: str | None
    delivery_address: str | None
    ready_by: datetime | None
    ready_for_pickup: bool
    assigned_at: datetime | None
    picked_up_at: datetime | None
    delivered_at: datetime | None


class CourierOut(BaseModel):
    id: str
    name: str
    available: bool
    current_delivery: DeliveryOut | None


def _delivery_out(d: Delivery) -> DeliveryOut:
    return DeliveryOut(
        id=d.id,
        order_id=d.id,
        state=d.delivery_state,
        restaurant_name=d.restaurant_name,
        pickup_address=d.pickup_address,
        delivery_address=d.delivery_address,
        ready_by=d.ready_by,
        ready_for_pickup=d.ready_for_pickup,
        assigned_at=d.assigned_at,
        picked_up_at=d.picked_up_at,
        delivered_at=d.delivered_at,
    )


async def _courier_out(session: AsyncSession, courier: Courier) -> CourierOut:
    current = (
        await session.get(Delivery, courier.current_delivery_id)
        if courier.current_delivery_id
        else None
    )
    return CourierOut(
        id=courier.id,
        name=courier.name,
        available=courier.available,
        current_delivery=_delivery_out(current) if current else None,
    )


# --------------------------------------------------------------------------- yardımcılar


async def _courier(session: AsyncSession, user: CurrentUser, lock: bool = False) -> Courier:
    courier = await session.get(Courier, user.id, with_for_update=lock)
    if courier is None:
        # Kayıttan hemen sonra UserRegistered henüz işlenmemiş olabilir (eventual consistency).
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Kurye profili henüz oluşmadı.")
    return courier


async def _my_delivery(session: AsyncSession, user: CurrentUser, delivery_id: str) -> Delivery:
    delivery = await session.get(Delivery, delivery_id, with_for_update=True)
    if delivery is None or delivery.courier_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Teslimat bulunamadı.")
    return delivery


def _conflict(exc: Exception) -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, str(exc))


# --------------------------------------------------------------------------- uçlar


@router.get("/couriers/me")
async def me(user: CourierDep, session: SessionDep) -> CourierOut:
    return await _courier_out(session, await _courier(session, user))


@router.put("/couriers/me/availability")
async def set_availability(
    body: AvailabilityIn, user: CourierDep, session: SessionDep
) -> CourierOut:
    """Müsait olan ve boştaki kuryeye bekleyen en eski teslimat hemen atanır."""
    await lock_assignments(session)
    courier = await _courier(session, user, lock=True)
    if body.available and not courier.available:
        courier.idle_since = datetime.now(UTC)  # boşta bekleme süresi şimdi başlar
    courier.available = body.available
    await assign_waiting_delivery(session, courier)
    await session.commit()
    logger.info(
        "courier availability changed",
        extra={"courier_id": courier.id, "available": courier.available},
    )
    return await _courier_out(session, courier)


@router.get("/deliveries/mine")
async def my_deliveries(user: CourierDep, session: SessionDep) -> list[DeliveryOut]:
    """Kuryenin aktif teslimatı (varsa) ve geçmişi; en yeni atanan önce."""
    rows = await session.scalars(
        select(Delivery)
        .where(Delivery.courier_id == user.id)
        .order_by(Delivery.assigned_at.desc(), Delivery.id)
    )
    return [_delivery_out(d) for d in rows]


@router.post("/deliveries/{delivery_id}/pickup")
async def pick_up(delivery_id: str, user: CourierDep, session: SessionDep) -> DeliveryOut:
    delivery = await _my_delivery(session, user, delivery_id)
    try:
        changed = delivery.pick_up()
    except (TicketNotReady, UnsupportedStateTransition) as exc:
        raise _conflict(exc) from exc
    if changed:
        # Kitchen bu event'le ticket'ı PICKED_UP yapar.
        publish(session, "DeliveryPickedUp", delivery, courierId=user.id)
        logger.info("delivery picked up", extra={"delivery_id": delivery.id})
    await session.commit()
    return _delivery_out(delivery)


@router.post("/deliveries/{delivery_id}/deliver")
async def deliver(delivery_id: str, user: CourierDep, session: SessionDep) -> DeliveryOut:
    """Teslim edilince kurye boşa çıkar; müsaitse bekleyen teslimat hemen ona atanır."""
    await lock_assignments(session)
    delivery = await _my_delivery(session, user, delivery_id)
    try:
        changed = delivery.deliver()
    except UnsupportedStateTransition as exc:
        raise _conflict(exc) from exc
    if changed:
        publish(session, "DeliveryDelivered", delivery, courierId=user.id)
        courier = await _courier(session, user, lock=True)
        courier.current_delivery_id = None
        courier.idle_since = datetime.now(UTC)
        await assign_waiting_delivery(session, courier)
        logger.info("delivery delivered", extra={"delivery_id": delivery.id})
    await session.commit()
    return _delivery_out(delivery)
