"""Order message handlers.

Restaurant menu copy: creating an order makes no synchronous call to Restaurant; the menu is
kept up to date here from `restaurant.events`.

- `RestaurantCreated`: stores the restaurant and its first menu.
- `MenuRevised`: replaces the whole menu (the event carries the full menu).

Both handlers are idempotent at the business level. Events of one restaurant share the Kafka
key (restaurantId), so their order is kept. Saga replies (`order.saga-replies`) go to the
saga manager (saga/framework.py).

`kitchen_consumer` reads `kitchen.events` in its own consumer group: `TicketDeclined` starts the
Decline Order Saga. It is separate so that waiting on it never blocks the saga replies.
"""

import logging
from decimal import Decimal
from typing import Any

from fd_common.messaging import Envelope, MessageConsumer
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from order_service.domain import OrderState
from order_service.models import Order, ReplicaMenuItem, ReplicaRestaurant
from order_service.saga import DECLINE_ORDER, saga_manager
from order_service.saga.framework import REPLY_TOPIC

RESTAURANT_EVENTS_TOPIC = "restaurant.events"
KITCHEN_EVENTS_TOPIC = "kitchen.events"

logger = logging.getLogger("order")
consumer = MessageConsumer("order", [RESTAURANT_EVENTS_TOPIC, REPLY_TOPIC])

# Every reply type the sagas wait for (VerifyConsumerReply, CreateTicketReply, ...) goes to one
# dispatcher.
for _reply_type in sorted(saga_manager.reply_types):
    consumer.on(_reply_type)(saga_manager.handle_reply)


async def _replace_menu(session: AsyncSession, restaurant_id: str, menu: list[dict[str, Any]]):
    await session.execute(
        delete(ReplicaMenuItem).where(ReplicaMenuItem.restaurant_id == restaurant_id)
    )
    if menu:
        await session.execute(
            insert(ReplicaMenuItem),
            [
                {
                    "id": item["id"],
                    "restaurant_id": restaurant_id,
                    "name": item["name"],
                    "price": Decimal(item["price"]),
                }
                for item in menu
            ],
        )


@consumer.on("RestaurantCreated")
async def on_restaurant_created(session: AsyncSession, event: Envelope) -> None:
    payload = event.payload
    values = {
        "id": payload["restaurantId"],
        "name": payload["name"],
        "minimum_order_amount": Decimal(payload["minimumOrderAmount"]),
    }
    stmt = insert(ReplicaRestaurant).values(**values)
    await session.execute(
        stmt.on_conflict_do_update(
            index_elements=[ReplicaRestaurant.id],
            set_={
                "name": stmt.excluded.name,
                "minimum_order_amount": stmt.excluded.minimum_order_amount,
            },
        )
    )
    await _replace_menu(session, values["id"], payload.get("menu", []))
    logger.info("restaurant replica created", extra={"restaurant_id": values["id"]})


@consumer.on("MenuRevised")
async def on_menu_revised(session: AsyncSession, event: Envelope) -> None:
    restaurant_id = event.payload["restaurantId"]
    exists = await session.scalar(
        select(ReplicaRestaurant.id).where(ReplicaRestaurant.id == restaurant_id)
    )
    if exists is None:
        # Should not happen with ordered events on one key; if it does, skip instead of creating a
        # restaurant without a menu.
        logger.warning(
            "menu revised for unknown restaurant", extra={"restaurant_id": restaurant_id}
        )
        return
    await _replace_menu(session, restaurant_id, event.payload.get("menu", []))
    logger.info("restaurant replica menu revised", extra={"restaurant_id": restaurant_id})


# --- restaurant declined (kitchen.events) ---


class OrderNotApprovedYet(Exception):
    """TicketDeclined arrived before the Create Order Saga marked the order APPROVED."""


class KitchenEventsConsumer(MessageConsumer):
    def is_transient(self, exc: BaseException) -> bool:
        # The saga approves the order within milliseconds: retry instead of dead-lettering.
        return isinstance(exc, OrderNotApprovedYet) or super().is_transient(exc)


kitchen_consumer = KitchenEventsConsumer("order-kitchen-events", [KITCHEN_EVENTS_TOPIC])


@kitchen_consumer.on("TicketDeclined")
async def on_ticket_declined(session: AsyncSession, event: Envelope) -> None:
    order_id = event.payload["orderId"]
    order = await session.get(Order, order_id, with_for_update=True)
    if order is None:
        logger.warning("ticket declined for unknown order", extra={"order_id": order_id})
        return
    if order.order_state is OrderState.APPROVAL_PENDING:
        raise OrderNotApprovedYet(order_id)
    if order.order_state is not OrderState.APPROVED:
        # The customer's cancel is already running or finished (Kitchen lets it complete).
        logger.info(
            "ticket declined: order already cancelling",
            extra={"order_id": order_id, "state": order.state},
        )
        return
    order.begin_decline(event.payload["reason"])
    await saga_manager.start(session, DECLINE_ORDER, order)
