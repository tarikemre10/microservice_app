"""Delivery message handlers.

- `UserRegistered` (auth.events): courier profile for courier users.
- `RestaurantCreated` (restaurant.events): restaurant copy for the pickup address.
- `OrderCreated` (order.events): copy of the delivery address.
- `TicketAccepted` (kitchen.events): opens the delivery and tries to assign a courier.
- `TicketReadyForPickup` (kitchen.events): the courier can now pick it up.
"""

import logging
from datetime import datetime

from fd_common.messaging import Envelope, MessageConsumer
from fd_common.security import Role
from sqlalchemy import update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from delivery_service.assignment import assign_courier, lock_assignments, publish
from delivery_service.domain import DeliveryState
from delivery_service.models import Courier, Delivery, DeliveryOrderAddress, DeliveryRestaurant

TOPICS = ["auth.events", "restaurant.events", "order.events", "kitchen.events"]

logger = logging.getLogger("delivery")
consumer = MessageConsumer("delivery", TOPICS)


@consumer.on("UserRegistered")
async def on_user_registered(session: AsyncSession, event: Envelope) -> None:
    payload = event.payload
    if payload.get("role") != Role.COURIER:
        return
    await session.execute(
        insert(Courier)
        .values(id=payload["userId"], name=payload["name"])
        .on_conflict_do_nothing(index_elements=[Courier.id])
    )
    logger.info("courier profile created", extra={"courier_id": payload["userId"]})


@consumer.on("RestaurantCreated")
async def on_restaurant_created(session: AsyncSession, event: Envelope) -> None:
    payload = event.payload
    stmt = insert(DeliveryRestaurant).values(
        id=payload["restaurantId"], name=payload["name"], address=payload["address"]
    )
    await session.execute(
        stmt.on_conflict_do_update(
            index_elements=[DeliveryRestaurant.id],
            set_={"name": stmt.excluded.name, "address": stmt.excluded.address},
        )
    )
    # They come from different topics, so TicketAccepted may be processed first (e.g. delivery lags
    # on restaurant.events): fill in the missing pickup info, like OrderCreated does.
    await session.execute(
        update(Delivery)
        .where(Delivery.restaurant_id == payload["restaurantId"], Delivery.pickup_address.is_(None))
        .values(restaurant_name=payload["name"], pickup_address=payload["address"])
    )


@consumer.on("OrderCreated")
async def on_order_created(session: AsyncSession, event: Envelope) -> None:
    order_id, address = event.payload["orderId"], event.payload["deliveryAddress"]
    await session.execute(
        insert(DeliveryOrderAddress)
        .values(order_id=order_id, delivery_address=address)
        .on_conflict_do_nothing(index_elements=[DeliveryOrderAddress.order_id])
    )
    # They come from different topics, so TicketAccepted may be processed first: fill in the
    # address.
    await session.execute(
        update(Delivery)
        .where(Delivery.id == order_id, Delivery.delivery_address.is_(None))
        .values(delivery_address=address)
    )


@consumer.on("TicketAccepted")
async def on_ticket_accepted(session: AsyncSession, event: Envelope) -> None:
    payload = event.payload
    order_id = payload["orderId"]
    await lock_assignments(session)
    if await session.get(Delivery, order_id) is not None:
        return  # same event again
    restaurant = await session.get(DeliveryRestaurant, payload["restaurantId"])
    address = await session.get(DeliveryOrderAddress, order_id)
    delivery = Delivery(
        id=order_id,
        restaurant_id=payload["restaurantId"],
        restaurant_name=restaurant.name if restaurant else None,
        pickup_address=restaurant.address if restaurant else None,
        delivery_address=address.delivery_address if address else None,
        ready_by=datetime.fromisoformat(payload["readyBy"]) if payload.get("readyBy") else None,
        ready_for_pickup=False,
        state=DeliveryState.WAITING_FOR_COURIER,
    )
    session.add(delivery)
    await session.flush()
    publish(session, "DeliveryScheduled", delivery, restaurantId=delivery.restaurant_id)
    logger.info("delivery scheduled", extra={"delivery_id": order_id})
    await assign_courier(session, delivery)


@consumer.on("TicketReadyForPickup")
async def on_ticket_ready(session: AsyncSession, event: Envelope) -> None:
    order_id = event.payload["orderId"]
    delivery = await session.get(Delivery, order_id, with_for_update=True)
    if delivery is None:
        # Same topic and key, so TicketAccepted is always processed first.
        logger.warning("ticket ready for unknown delivery", extra={"order_id": order_id})
        return
    delivery.ready_for_pickup = True
