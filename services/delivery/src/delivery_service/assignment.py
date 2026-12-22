"""Courier assignment: matches a delivery with an available, idle courier.

Two triggers:
- A new delivery is opened (TicketAccepted) -> the courier idle the longest (`idle_since`).
- A courier becomes idle (available again or finished a delivery) -> the oldest waiting
  delivery.

Concurrency: every assigning transaction first takes one Postgres advisory lock
(`pg_advisory_xact_lock`, released at the end of the transaction). Row locks or `SKIP LOCKED`
are not enough: if a courier becomes available while a new delivery is opened, neither side
sees the other's uncommitted change and the courier stays idle while the delivery waits. With
a single lock assignments run one after another and each sees the last committed state.
"""

import logging
import zlib

from fd_common.messaging import publish_event
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from delivery_service.domain import DeliveryState
from delivery_service.models import Courier, Delivery

EVENTS_TOPIC = "delivery.events"
ASSIGNMENT_LOCK = zlib.crc32(b"delivery-assignment")

logger = logging.getLogger("delivery")


async def lock_assignments(session: AsyncSession) -> None:
    await session.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": ASSIGNMENT_LOCK})


def publish(session: AsyncSession, type: str, delivery: Delivery, **extra: str | None) -> None:
    payload = {"deliveryId": delivery.id, "orderId": delivery.id, **extra}
    publish_event(session, EVENTS_TOPIC, type, payload, key=delivery.id)


def _assign(session: AsyncSession, delivery: Delivery, courier: Courier) -> None:
    delivery.assign(courier)
    courier.current_delivery_id = delivery.id
    publish(session, "CourierAssigned", delivery, courierId=courier.id, courierName=courier.name)
    logger.info("courier assigned", extra={"delivery_id": delivery.id, "courier_id": courier.id})


async def assign_courier(session: AsyncSession, delivery: Delivery) -> Courier | None:
    """Assigns the courier idle the longest to a waiting delivery; None if there is no courier."""
    courier = await session.scalar(
        select(Courier)
        .where(Courier.available, Courier.current_delivery_id.is_(None))
        .order_by(Courier.idle_since, Courier.id)
        .limit(1)
        .with_for_update()
    )
    if courier is None:
        logger.info("no free courier, delivery waits", extra={"delivery_id": delivery.id})
        return None
    _assign(session, delivery, courier)
    return courier


async def assign_waiting_delivery(session: AsyncSession, courier: Courier) -> Delivery | None:
    """Assigns the oldest waiting delivery to an idle courier; None if nothing is waiting."""
    if not courier.is_free:
        return None
    delivery = await session.scalar(
        select(Delivery)
        .where(Delivery.state == DeliveryState.WAITING_FOR_COURIER)
        .order_by(Delivery.created_at, Delivery.id)
        .limit(1)
        .with_for_update()
    )
    if delivery is None:
        return None
    _assign(session, delivery, courier)
    return delivery
