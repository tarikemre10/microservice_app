"""Delivery servisinin iş akışları: kurye ekranı (setCourierAvailability, findMyDeliveries,
noteDeliveryPickedUp, noteDeliveryDelivered).

HTTP bilmez. Kurye atamasının kendisi assignment.py'dedir (advisory lock ile sıraya girer).
Geçersiz adımda domain hataları (`TicketNotReady`, `UnsupportedStateTransition`) yukarı çıkar.
"""

import logging
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from delivery_service.assignment import assign_waiting_delivery, lock_assignments, publish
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
        # Kayıttan hemen sonra UserRegistered henüz işlenmemiş olabilir (eventual consistency).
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
    """Kurye ve elindeki teslimat (yoksa None)."""
    courier = await _courier(session, courier_id)
    return courier, await _current_delivery(session, courier)


async def set_availability(
    session: AsyncSession, courier_id: str, available: bool
) -> tuple[Courier, Delivery | None]:
    """Müsait olan ve boştaki kuryeye bekleyen en eski teslimat hemen atanır."""
    await lock_assignments(session)
    courier = await _courier(session, courier_id, lock=True)
    if available and not courier.available:
        courier.idle_since = datetime.now(UTC)  # boşta bekleme süresi şimdi başlar
    courier.available = available
    await assign_waiting_delivery(session, courier)
    await session.commit()
    logger.info(
        "courier availability changed",
        extra={"courier_id": courier.id, "available": courier.available},
    )
    return courier, await _current_delivery(session, courier)


async def my_deliveries(session: AsyncSession, courier_id: str) -> list[Delivery]:
    """Kuryenin aktif teslimatı (varsa) ve geçmişi; en yeni atanan önce."""
    rows = await session.scalars(
        select(Delivery)
        .where(Delivery.courier_id == courier_id)
        .order_by(Delivery.assigned_at.desc(), Delivery.id)
    )
    return list(rows)


async def pick_up(session: AsyncSession, courier_id: str, delivery_id: str) -> Delivery:
    delivery = await _my_delivery(session, courier_id, delivery_id)
    if delivery.pick_up():  # hazır değilse TicketNotReady
        # Kitchen bu event'le ticket'ı PICKED_UP yapar.
        publish(session, "DeliveryPickedUp", delivery, courierId=courier_id)
        logger.info("delivery picked up", extra={"delivery_id": delivery.id})
    await session.commit()
    return delivery


async def deliver(session: AsyncSession, courier_id: str, delivery_id: str) -> Delivery:
    """Teslim edilince kurye boşa çıkar; müsaitse bekleyen teslimat hemen ona atanır."""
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
