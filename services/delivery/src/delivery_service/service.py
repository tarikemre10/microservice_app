"""Delivery workflows for the courier screen.

Courier assignment itself is in assignment.py (serialized by an advisory lock).
"""

import logging
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from delivery_service.assignment import (
    assign_courier,
    assign_waiting_delivery,
    lock_assignments,
    publish,
)
from delivery_service.models import Courier, Delivery

logger = logging.getLogger("delivery")


class ServiceError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class NotFound(ServiceError):
    pass


async def _courier(session: AsyncSession, courier_id: str, lock: bool = False) -> Courier:
    courier = await session.get(Courier, courier_id, with_for_update=lock)
    if courier is None:
        # Right after registration UserRegistered may not be processed yet (eventual consistency).
        raise NotFound("Kurye profili henüz oluşmadı.")
    return courier


async def _current_delivery(session: AsyncSession, courier: Courier) -> Delivery | None:
    if not courier.current_delivery_id:
        return None
    return await session.get(Delivery, courier.current_delivery_id)


async def _my_delivery(session: AsyncSession, courier_id: str, delivery_id: str) -> Delivery:
    delivery = await session.get(Delivery, delivery_id, with_for_update=True)
    if delivery is None or delivery.courier_id != courier_id:
        raise NotFound("Teslimat bulunamadı.")
    return delivery


async def get_courier(session: AsyncSession, courier_id: str) -> tuple[Courier, Delivery | None]:
    """The courier and their current delivery (or None)."""
    courier = await _courier(session, courier_id)
    return courier, await _current_delivery(session, courier)


async def set_availability(
    session: AsyncSession, courier_id: str, available: bool
) -> tuple[Courier, Delivery | None]:
    """An available, idle courier immediately gets the oldest waiting delivery."""
    await lock_assignments(session)
    courier = await _courier(session, courier_id, lock=True)
    if available and not courier.available:
        courier.idle_since = datetime.now(UTC)  # idle time starts now
    courier.available = available
    await assign_waiting_delivery(session, courier)
    await session.commit()
    logger.info(
        "courier availability changed",
        extra={"courier_id": courier.id, "available": courier.available},
    )
    return courier, await _current_delivery(session, courier)


async def my_deliveries(session: AsyncSession, courier_id: str) -> list[Delivery]:
    """The courier's active delivery (if any) and history, newest assignment first."""
    rows = await session.scalars(
        select(Delivery)
        .where(Delivery.courier_id == courier_id)
        .order_by(Delivery.assigned_at.desc(), Delivery.id)
    )
    return list(rows)


async def pick_up(session: AsyncSession, courier_id: str, delivery_id: str) -> Delivery:
    delivery = await _my_delivery(session, courier_id, delivery_id)
    if delivery.pick_up():  # TicketNotReady if not ready
        # Kitchen marks the ticket PICKED_UP from this event.
        publish(session, "DeliveryPickedUp", delivery, courierId=courier_id)
        logger.info("delivery picked up", extra={"delivery_id": delivery.id})
    await session.commit()
    return delivery


async def deliver(session: AsyncSession, courier_id: str, delivery_id: str) -> Delivery:
    """After delivery the courier is idle and, if available, gets the next waiting delivery."""
    await lock_assignments(session)
    delivery = await _my_delivery(session, courier_id, delivery_id)
    if delivery.deliver():
        publish(session, "DeliveryDelivered", delivery, courierId=courier_id)
        courier = await _courier(session, courier_id, lock=True)
        courier.current_delivery_id = None
        courier.idle_since = datetime.now(UTC)
        await assign_waiting_delivery(session, courier)
        logger.info("delivery delivered", extra={"delivery_id": delivery.id})
    await session.commit()
    return delivery


async def release(
    session: AsyncSession, courier_id: str, delivery_id: str
) -> tuple[Courier, Delivery | None]:
    """The courier gives back a delivery before pickup and goes on a break.

    The delivery is offered to the next available courier right away (or waits), under the same
    assignment lock as every other assignment.
    """
    await lock_assignments(session)
    delivery = await _my_delivery(session, courier_id, delivery_id)
    delivery.release()  # UnsupportedStateTransition after pickup
    courier = await _courier(session, courier_id, lock=True)
    courier.current_delivery_id = None
    courier.available = False  # so the same delivery is not assigned back
    publish(session, "CourierReleased", delivery, courierId=courier_id)
    await assign_courier(session, delivery)
    await session.commit()
    logger.info("delivery released", extra={"delivery_id": delivery.id, "courier_id": courier_id})
    return courier, None
