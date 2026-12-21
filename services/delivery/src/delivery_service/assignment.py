"""Kurye atama: bir teslimat ile müsait ve boştaki bir kuryeyi eşleştirir.

İki tetikleyici vardır:
- Yeni teslimat açıldı (TicketAccepted) → en uzun süredir boşta bekleyen kurye (`idle_since`).
- Bir kurye boşa çıktı (müsait oldu ya da teslimatı bitirdi) → en eski bekleyen teslimat.

**Eşzamanlılık (K101):** Atama yapan her transaction önce tek bir Postgres advisory lock'u alır
(`pg_advisory_xact_lock`, transaction bitince kendiliğinden bırakılır). Satır kilidi ya da
`SKIP LOCKED` tek başına yetmez: kurye müsait olurken aynı anda yeni teslimat açılırsa, iki taraf
da diğerinin henüz commit edilmemiş değişikliğini göremez ve kurye boşta, teslimat bekler kalır.
Tek kilitle atamalar sıraya girer; her biri diğerinin commit ettiği son durumu görür.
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
    """Bekleyen teslimata en uzun süredir boşta olan kuryeyi atar; kurye yoksa None."""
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
    """Boştaki kuryeye en eski bekleyen teslimatı atar; bekleyen yoksa None."""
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
