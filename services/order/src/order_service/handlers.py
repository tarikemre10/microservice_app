"""Order servisinin mesaj karşılayıcıları.

Restoran menüsü kopyası (replica): sipariş oluştururken Restaurant servisine senkron çağrı
yapılmaz; menü `restaurant.events`'ten gelen event'lerle burada güncel tutulur.

- `RestaurantCreated`: restoranı ve ilk menüsünü yazar.
- `MenuRevised`: menünün tamamını değiştirir (event tam menüyü taşır, bkz. K72).

İki handler da iş seviyesinde idempotenttir: aynı event tekrar işlense de sonuç aynıdır.
Aynı restoranın event'leri aynı Kafka anahtarıyla (restaurantId) geldiği için sırası korunur.
Saga cevapları (`order.saga-replies`) saga yöneticisine gider (saga/framework.py).
"""

import logging
from decimal import Decimal
from typing import Any

from fd_common.messaging import Envelope, MessageConsumer
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from order_service.models import ReplicaMenuItem, ReplicaRestaurant
from order_service.saga import saga_manager
from order_service.saga.framework import REPLY_TOPIC

RESTAURANT_EVENTS_TOPIC = "restaurant.events"

logger = logging.getLogger("order")
consumer = MessageConsumer("order", [RESTAURANT_EVENTS_TOPIC, REPLY_TOPIC])

# Sagaların beklediği her cevap türü (VerifyConsumerReply, CreateTicketReply, ...) tek dağıtıcıya.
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
        # Aynı anahtarla sıralı geldiği için olmamalı; olursa menüsüz restoran açmak yerine atla.
        logger.warning(
            "menu revised for unknown restaurant", extra={"restaurant_id": restaurant_id}
        )
        return
    await _replace_menu(session, restaurant_id, event.payload.get("menu", []))
    logger.info("restaurant replica menu revised", extra={"restaurant_id": restaurant_id})
