"""Kitchen servisinin iş akışları: restoranın ticket ekranı (findTickets, acceptOrder, ...).

HTTP bilmez. Restoran kullanıcısı yalnızca kendi restoranının ticket'larını görür ve yönetir.
Durum değişince ilgili event (`TicketAccepted`, ...) aynı transaction'da yayınlanır. Geçersiz
geçişte domain hatası (`UnsupportedStateTransition`) yukarı çıkar.
"""

import logging
from collections.abc import Callable
from datetime import datetime
from typing import Any

from fd_common.messaging import publish_event
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kitchen_service.domain import ACTIVE_STATES, HIDDEN_STATES, TicketAction, TicketState
from kitchen_service.models import KitchenRestaurant, Ticket

EVENTS_TOPIC = "kitchen.events"
logger = logging.getLogger("kitchen")


class ServiceError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class NotFound(ServiceError):
    pass


async def _my_restaurant_id(session: AsyncSession, owner_id: str) -> str | None:
    return await session.scalar(
        select(KitchenRestaurant.id).where(KitchenRestaurant.owner_user_id == owner_id)
    )


async def _locked_ticket(session: AsyncSession, owner_id: str, ticket_id: str) -> Ticket:
    """Kullanıcının restoranına ait ticket'ı satır kilidiyle getirir; değilse NotFound."""
    restaurant_id = await _my_restaurant_id(session, owner_id)
    ticket = await session.get(Ticket, ticket_id, with_for_update=True)
    if (
        ticket is None
        or ticket.ticket_state in HIDDEN_STATES
        or ticket.restaurant_id != restaurant_id
    ):
        raise NotFound("Ticket bulunamadı.")
    return ticket


async def _change(
    session: AsyncSession,
    owner_id: str,
    ticket_id: str,
    apply: Callable[[Ticket], bool],
    event_type: str,
    extra_payload: dict[str, Any] | None = None,
) -> Ticket:
    """Ticket'ı kilitler, geçişi uygular; durum değiştiyse event yayınlar ve commit eder.

    Tekrar gelen istek (aynı hedef durum) değişiklik yapmaz, event de yayınlanmaz.
    """
    ticket = await _locked_ticket(session, owner_id, ticket_id)
    if apply(ticket):  # geçersizse UnsupportedStateTransition (ör. CANCEL_PENDING kilidi)
        payload = {"orderId": ticket.id, "restaurantId": ticket.restaurant_id}
        publish_event(
            session, EVENTS_TOPIC, event_type, payload | (extra_payload or {}), key=ticket.id
        )
        logger.info("ticket state changed", extra={"order_id": ticket.id, "state": ticket.state})
    await session.commit()
    return ticket


async def find_tickets(
    session: AsyncSession, owner_id: str, states: list[TicketState] | None
) -> list[Ticket]:
    restaurant_id = await _my_restaurant_id(session, owner_id)
    if restaurant_id is None:
        return []
    visible = [s for s in (states or ACTIVE_STATES) if s not in HIDDEN_STATES]
    rows = await session.scalars(
        select(Ticket)
        .where(Ticket.restaurant_id == restaurant_id, Ticket.state.in_(visible))
        .order_by(Ticket.created_at, Ticket.id)
    )
    return list(rows)


async def accept(
    session: AsyncSession, owner_id: str, ticket_id: str, ready_by: datetime
) -> Ticket:
    """acceptOrder: ticket ACCEPTED olur; bundan sonra sipariş iptal edilemez (S6)."""
    return await _change(
        session,
        owner_id,
        ticket_id,
        lambda t: t.accept(ready_by),
        "TicketAccepted",
        {"readyBy": ready_by.isoformat()},
    )


async def start_preparing(session: AsyncSession, owner_id: str, ticket_id: str) -> Ticket:
    return await _change(
        session,
        owner_id,
        ticket_id,
        lambda t: t.apply_action(TicketAction.START_PREPARING),
        "TicketPreparationStarted",
    )


async def mark_ready(session: AsyncSession, owner_id: str, ticket_id: str) -> Ticket:
    return await _change(
        session,
        owner_id,
        ticket_id,
        lambda t: t.apply_action(TicketAction.MARK_READY),
        "TicketReadyForPickup",
    )
