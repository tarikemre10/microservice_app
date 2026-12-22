"""Projects events into the MongoDB read model (orders collection, `_id` = orderId).

Idempotency: Mongo in compose is a single node without multi-document transactions. So
instead of a `processed_messages` table the processed message ids are kept in the document
itself (`applied`) and each event is applied with a single `update_one`:

    filter: {_id: orderId, applied: {$ne: messageId}}   (upsert)

A single-document update is atomic in Mongo. If the message was already applied the filter
does not match, the upsert tries to insert the same `_id` and gets DuplicateKeyError ->
"duplicate".
"""

import logging
from typing import Any

from fd_common.messaging import BaseMessageConsumer, Envelope
from pymongo.asynchronous.collection import AsyncCollection
from pymongo.errors import ConnectionFailure, DuplicateKeyError

from order_history_service.status import EVENT_STAGES, LOWERING_EVENTS

TOPICS = ["order.events", "kitchen.events", "delivery.events"]
GROUP_ID = "order-history"

logger = logging.getLogger("order_history")


def _fields(event: Envelope) -> dict[str, Any]:
    """Event-specific `$set` fields (states are written separately with `$max`)."""
    p = event.payload
    match event.type:
        case "OrderCreated":
            return {
                "consumerId": p["consumerId"],
                "restaurantId": p["restaurantId"],
                "restaurantName": p["restaurantName"],
                "lineItems": p["lineItems"],
                "total": p["total"],
                "deliveryAddress": p["deliveryAddress"],
                "createdAt": event.occurred_at,
            }
        case "OrderRejected":
            return {"rejectionReason": p.get("reason")}
        case "OrderCancelled":
            return {"declineReason": p.get("declineReason")}
        case "TicketAccepted":
            return {"readyBy": p.get("readyBy")}
        case "CourierAssigned":
            return {"courierName": p.get("courierName")}
        case "CourierReleased":
            return {"courierName": None}
    return {}


async def apply_event(orders: AsyncCollection, event: Envelope) -> bool:
    """Applies the event to the read model; returns False if it was already applied."""
    field, stage = EVENT_STAGES[event.type]
    order_id = event.payload["orderId"]
    update: dict[str, Any] = {
        "$set": _fields(event),
        "$max": {"updatedAt": event.occurred_at},
        "$push": {"timeline": {"type": event.type, "at": event.occurred_at}},
        "$addToSet": {"applied": event.message_id},
    }
    if event.type in LOWERING_EVENTS:
        update["$min"] = {field: int(stage)}
    else:
        update["$max"][field] = int(stage)
    try:
        await orders.update_one(
            {"_id": order_id, "applied": {"$ne": event.message_id}}, update, upsert=True
        )
    except DuplicateKeyError:
        return False
    return True


class ProjectionConsumer(BaseMessageConsumer):
    """Order History consumer: idempotency in Mongo with a single-document update."""

    def __init__(self) -> None:
        super().__init__(GROUP_ID, TOPICS)
        self.orders: AsyncCollection | None = None
        for event_type in EVENT_STAGES:
            self.on(event_type)(apply_event)

    def attach(self, orders: AsyncCollection) -> None:
        self.orders = orders

    def is_transient(self, exc: BaseException) -> bool:
        # Mongo is unreachable (AutoReconnect, ServerSelectionTimeout, NetworkTimeout): do not lose
        # the message, wait until Mongo is back.
        return isinstance(exc, ConnectionFailure) or super().is_transient(exc)

    async def _process(self, envelope: Envelope, handler: Any) -> bool:
        assert self.orders is not None, "consumer'a koleksiyon bağlanmadan handle() çağrıldı"
        return await handler(self.orders, envelope)


consumer = ProjectionConsumer()
