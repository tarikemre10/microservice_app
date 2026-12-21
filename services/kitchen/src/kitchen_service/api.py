"""Kitchen servisinin HTTP uçları: restoranın ticket ekranı (findTickets, acceptOrder, ...).

Restoran kullanıcısı yalnızca kendi restoranının ticket'larını görür ve yönetir.
Durum değişince ilgili event (`TicketAccepted`, ...) aynı transaction'da yayınlanır.
"""

import logging
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fd_common import get_session
from fd_common.messaging import publish_event
from fd_common.security import CurrentUser, Role, require_roles
from pydantic import AwareDatetime, BaseModel, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kitchen_service.domain import (
    ACTIVE_STATES,
    TicketAction,
    TicketState,
    UnsupportedStateTransition,
)
from kitchen_service.models import KitchenRestaurant, Ticket

EVENTS_TOPIC = "kitchen.events"
MAX_READY_AHEAD = timedelta(hours=24)
# Saga sürerken (CREATE_PENDING) ve saga'da reddedilen ticket'lar restorana hiç gösterilmez.
HIDDEN_STATES = frozenset({TicketState.CREATE_PENDING, TicketState.CREATE_REJECTED})

logger = logging.getLogger("kitchen")
router = APIRouter(tags=["kitchen"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]
OwnerDep = Annotated[CurrentUser, Depends(require_roles(Role.RESTAURANT))]


# --------------------------------------------------------------------------- şemalar


class AcceptIn(BaseModel):
    # Mutlak saat, saat dilimiyle (ör. "2026-12-22T19:30:00+03:00"); gelecekte olmalı.
    ready_by: AwareDatetime

    @field_validator("ready_by")
    @classmethod
    def _in_future(cls, value: datetime) -> datetime:
        now = datetime.now(UTC)
        if value <= now:
            raise ValueError("Hazır olma saati gelecekte olmalıdır.")
        if value > now + MAX_READY_AHEAD:
            raise ValueError("Hazır olma saati en fazla 24 saat sonrası olabilir.")
        return value


class TicketLineItemOut(BaseModel):
    menu_item_id: str
    name: str
    quantity: int


class TicketOut(BaseModel):
    id: str
    order_id: str
    restaurant_id: str
    state: TicketState
    ready_by: datetime | None
    accepted_at: datetime | None
    line_items: list[TicketLineItemOut]
    created_at: datetime


def _out(ticket: Ticket) -> TicketOut:
    return TicketOut(
        id=ticket.id,
        order_id=ticket.id,
        restaurant_id=ticket.restaurant_id,
        state=ticket.ticket_state,
        ready_by=ticket.ready_by,
        accepted_at=ticket.accepted_at,
        line_items=[
            TicketLineItemOut(menu_item_id=li.menu_item_id, name=li.name, quantity=li.quantity)
            for li in ticket.line_items
        ],
        created_at=ticket.created_at,
    )


# --------------------------------------------------------------------------- yardımcılar


async def _my_restaurant_id(session: AsyncSession, user: CurrentUser) -> str | None:
    return await session.scalar(
        select(KitchenRestaurant.id).where(KitchenRestaurant.owner_user_id == user.id)
    )


async def _locked_ticket(session: AsyncSession, user: CurrentUser, ticket_id: str) -> Ticket:
    """Kullanıcının restoranına ait ticket'ı satır kilidiyle getirir; değilse 404."""
    restaurant_id = await _my_restaurant_id(session, user)
    ticket = await session.get(Ticket, ticket_id, with_for_update=True)
    if (
        ticket is None
        or ticket.ticket_state in HIDDEN_STATES
        or ticket.restaurant_id != restaurant_id
    ):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ticket bulunamadı.")
    return ticket


def _apply_or_409(ticket: Ticket, action: TicketAction) -> bool:
    try:
        return ticket.apply_action(action)
    except UnsupportedStateTransition as exc:
        # Örn. CANCEL_PENDING (iptal sürüyor, semantic lock) ya da sıra dışı adım.
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc


async def _change(
    session: AsyncSession,
    ticket: Ticket,
    action: TicketAction,
    event_type: str,
    extra_payload: dict[str, Any] | None = None,
) -> TicketOut:
    if _apply_or_409(ticket, action):
        payload = {"orderId": ticket.id, "restaurantId": ticket.restaurant_id}
        publish_event(
            session, EVENTS_TOPIC, event_type, payload | (extra_payload or {}), key=ticket.id
        )
        logger.info("ticket state changed", extra={"order_id": ticket.id, "state": ticket.state})
    # Tekrar gelen istek (aynı hedef durum) değişiklik yapmaz, event de yayınlanmaz.
    await session.commit()
    return _out(ticket)


# --------------------------------------------------------------------------- uçlar


@router.get("/tickets")
async def find_tickets(
    user: OwnerDep,
    session: SessionDep,
    state: Annotated[list[TicketState] | None, Query()] = None,
) -> list[TicketOut]:
    restaurant_id = await _my_restaurant_id(session, user)
    if restaurant_id is None:
        return []
    states = [s for s in (state or ACTIVE_STATES) if s not in HIDDEN_STATES]
    rows = await session.scalars(
        select(Ticket)
        .where(Ticket.restaurant_id == restaurant_id, Ticket.state.in_(states))
        .order_by(Ticket.created_at, Ticket.id)
    )
    return [_out(t) for t in rows]


@router.post("/tickets/{ticket_id}/accept")
async def accept_ticket(
    ticket_id: str, body: AcceptIn, user: OwnerDep, session: SessionDep
) -> TicketOut:
    """acceptOrder: ticket ACCEPTED olur; bundan sonra sipariş iptal edilemez (S6)."""
    ticket = await _locked_ticket(session, user, ticket_id)
    if ticket.ticket_state is TicketState.AWAITING_ACCEPTANCE:
        ticket.ready_by = body.ready_by
        ticket.accepted_at = datetime.now(UTC)
    return await _change(
        session,
        ticket,
        TicketAction.ACCEPT,
        "TicketAccepted",
        {"readyBy": body.ready_by.isoformat()},
    )


@router.post("/tickets/{ticket_id}/preparing")
async def start_preparing(ticket_id: str, user: OwnerDep, session: SessionDep) -> TicketOut:
    ticket = await _locked_ticket(session, user, ticket_id)
    return await _change(session, ticket, TicketAction.START_PREPARING, "TicketPreparationStarted")


@router.post("/tickets/{ticket_id}/ready")
async def mark_ready(ticket_id: str, user: OwnerDep, session: SessionDep) -> TicketOut:
    ticket = await _locked_ticket(session, user, ticket_id)
    return await _change(session, ticket, TicketAction.MARK_READY, "TicketReadyForPickup")
