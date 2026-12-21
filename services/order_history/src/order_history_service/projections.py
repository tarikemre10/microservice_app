"""Event'leri MongoDB okuma modeline (orders koleksiyonu, `_id` = orderId) yansıtır.

**Idempotency (K105):** Compose'daki Mongo tek node'dur; çok dokümanlı transaction yoktur.
Bu yüzden Postgres'teki `processed_messages` yerine işlenen mesaj id'leri dokümanın kendisinde
(`applied`) tutulur ve her event **tek bir** `update_one` ile uygulanır:

    filtre: {_id: orderId, applied: {$ne: messageId}}   (upsert)

Tek doküman güncellemesi Mongo'da atomiktir. Mesaj daha önce işlendiyse filtre eşleşmez,
upsert aynı `_id` ile yeni doküman eklemeye çalışır ve DuplicateKeyError alır → "tekrar".
"""

import logging
from typing import Any

from fd_common.messaging import BaseMessageConsumer, Envelope
from pymongo.asynchronous.collection import AsyncCollection
from pymongo.errors import ConnectionFailure, DuplicateKeyError

from order_history_service.status import EVENT_STAGES

TOPICS = ["order.events", "kitchen.events", "delivery.events"]
GROUP_ID = "order-history"

logger = logging.getLogger("order_history")


def _fields(event: Envelope) -> dict[str, Any]:
    """Event'e özgü `$set` alanları (durumlar `$max` ile ayrıca yazılır)."""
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
        case "TicketAccepted":
            return {"readyBy": p.get("readyBy")}
        case "CourierAssigned":
            return {"courierName": p.get("courierName")}
    return {}


async def apply_event(orders: AsyncCollection, event: Envelope) -> bool:
    """Event'i okuma modeline uygular; daha önce uygulandıysa False döner."""
    field, stage = EVENT_STAGES[event.type]
    order_id = event.payload["orderId"]
    try:
        await orders.update_one(
            {"_id": order_id, "applied": {"$ne": event.message_id}},
            {
                "$set": _fields(event),
                "$max": {field: int(stage), "updatedAt": event.occurred_at},
                "$push": {"timeline": {"type": event.type, "at": event.occurred_at}},
                "$addToSet": {"applied": event.message_id},
            },
            upsert=True,
        )
    except DuplicateKeyError:
        return False
    return True


class ProjectionConsumer(BaseMessageConsumer):
    """Order History consumer'ı: idempotency Mongo'da, tek doküman güncellemesiyle (K105)."""

    def __init__(self) -> None:
        super().__init__(GROUP_ID, TOPICS)
        self.orders: AsyncCollection | None = None
        for event_type in EVENT_STAGES:
            self.on(event_type)(apply_event)

    def attach(self, orders: AsyncCollection) -> None:
        self.orders = orders

    def is_transient(self, exc: BaseException) -> bool:
        # Mongo'ya ulaşılamıyor (AutoReconnect, ServerSelectionTimeout, NetworkTimeout):
        # mesaj kaybolmasın, Mongo gelene kadar beklenir.
        return isinstance(exc, ConnectionFailure) or super().is_transient(exc)

    async def _process(self, envelope: Envelope, handler: Any) -> bool:
        assert self.orders is not None, "consumer'a koleksiyon bağlanmadan handle() çağrıldı"
        return await handler(self.orders, envelope)


consumer = ProjectionConsumer()
