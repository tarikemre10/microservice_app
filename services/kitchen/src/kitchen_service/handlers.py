"""Kitchen servisinin mesaj karşılayıcıları.

- `RestaurantCreated` (restaurant.events): restoran sahipliği kopyası.
- Saga komutları (kitchen.commands): `CreateTicket`, `ApproveTicket`, `RejectTicket`,
  `BeginCancelTicket`, `ConfirmCancelTicket`. Her komuta `order.saga-replies`'a cevap gider.
- `DeliveryPickedUp` (delivery.events): ticket PICKED_UP olur.

Komutlar iş seviyesinde de idempotenttir: ticket zaten hedef durumdaysa SUCCESS döner (K86).
"""

import logging

from fd_common.messaging import Envelope, MessageConsumer, Outcome, reply
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from kitchen_service.domain import (
    ACCEPTED_STATES,
    TicketAction,
    TicketState,
    UnsupportedStateTransition,
)
from kitchen_service.models import KitchenRestaurant, Ticket, TicketLineItem

RESTAURANT_EVENTS_TOPIC = "restaurant.events"
DELIVERY_EVENTS_TOPIC = "delivery.events"
COMMANDS_TOPIC = "kitchen.commands"

# FAILURE nedenleri
RESTAURANT_NOT_FOUND = "RESTAURANT_NOT_FOUND"
TICKET_NOT_FOUND = "TICKET_NOT_FOUND"
TICKET_ALREADY_ACCEPTED = "TICKET_ALREADY_ACCEPTED"
INVALID_TICKET_STATE = "INVALID_TICKET_STATE"

logger = logging.getLogger("kitchen")
consumer = MessageConsumer(
    "kitchen", [COMMANDS_TOPIC, RESTAURANT_EVENTS_TOPIC, DELIVERY_EVENTS_TOPIC]
)


@consumer.on("RestaurantCreated")
async def on_restaurant_created(session: AsyncSession, event: Envelope) -> None:
    payload = event.payload
    await session.execute(
        insert(KitchenRestaurant)
        .values(id=payload["restaurantId"], owner_user_id=payload["ownerUserId"])
        .on_conflict_do_nothing(index_elements=[KitchenRestaurant.id])
    )
    logger.info("restaurant ownership stored", extra={"restaurant_id": payload["restaurantId"]})


# --------------------------------------------------------------------------- saga komutları


@consumer.on("CreateTicket")
async def on_create_ticket(session: AsyncSession, command: Envelope) -> None:
    """Create Order Saga adım 3 (compensatable). Ticket CREATE_PENDING açılır."""
    payload = command.payload
    order_id = payload["orderId"]
    if await session.get(Ticket, order_id) is None:  # tekrar gelen komut yeni ticket açmaz
        if await session.get(KitchenRestaurant, payload["restaurantId"]) is None:
            logger.warning("create ticket: unknown restaurant", extra={"order_id": order_id})
            reply(session, command, Outcome.FAILURE, {"reason": RESTAURANT_NOT_FOUND})
            return
        session.add(
            Ticket(
                id=order_id,
                restaurant_id=payload["restaurantId"],
                state=TicketState.CREATE_PENDING,
                line_items=[
                    TicketLineItem(
                        position=i,
                        menu_item_id=li["menuItemId"],
                        name=li["name"],
                        quantity=li["quantity"],
                    )
                    for i, li in enumerate(payload["lineItems"])
                ],
            )
        )
        logger.info("ticket created", extra={"order_id": order_id})
    reply(session, command, Outcome.SUCCESS, {"ticketId": order_id})


async def _transition(session: AsyncSession, command: Envelope, action: TicketAction) -> None:
    """Ticket'ı kilitleyip geçişi uygular ve sonucu saga'ya bildirir."""
    order_id = command.payload["orderId"]
    # Satır kilidi: restoranın aynı anda yaptığı "kabul" ile yarışırsa biri bekler (K87).
    ticket = await session.get(Ticket, order_id, with_for_update=True)
    if ticket is None and action is TicketAction.REJECT:
        # Compensation idempotent olmalı: ticket hiç açılmadıysa (CreateTicket zaman aşımına
        # uğradı, FAILURE döndü ya da dead letter'a düştü) geri alınacak bir şey yoktur.
        # FAILURE dönülseydi saga FAILED olur, sipariş APPROVAL_PENDING'de takılı kalırdı.
        logger.info("reject ticket: no ticket, nothing to compensate", extra={"order_id": order_id})
        reply(session, command, Outcome.SUCCESS, {"ticketId": order_id})
        return
    if ticket is None:
        reason = TICKET_NOT_FOUND
    else:
        try:
            ticket.apply_action(action)
        except UnsupportedStateTransition:
            reason = (
                TICKET_ALREADY_ACCEPTED
                if ticket.ticket_state in ACCEPTED_STATES
                else INVALID_TICKET_STATE
            )
        else:
            reply(session, command, Outcome.SUCCESS, {"ticketId": order_id})
            return
    logger.warning(
        "ticket command failed",
        extra={"order_id": order_id, "command": command.type, "reason": reason},
    )
    reply(session, command, Outcome.FAILURE, {"reason": reason})


def _register(command_type: str, action: TicketAction) -> None:
    async def handler(session: AsyncSession, command: Envelope) -> None:
        await _transition(session, command, action)

    handler.__name__ = f"on_{action}"
    consumer.on(command_type)(handler)


_register("ApproveTicket", TicketAction.APPROVE)  # Create Order Saga adım 5 (retriable)
_register("RejectTicket", TicketAction.REJECT)  # adım 3'ün compensation'ı
_register("BeginCancelTicket", TicketAction.BEGIN_CANCEL)  # Cancel Order Saga pivot
_register("ConfirmCancelTicket", TicketAction.CONFIRM_CANCEL)  # Cancel Order Saga adım 4


# --------------------------------------------------------------------------- teslimat


@consumer.on("DeliveryPickedUp")
async def on_delivery_picked_up(session: AsyncSession, event: Envelope) -> None:
    order_id = event.payload["orderId"]
    ticket = await session.get(Ticket, order_id, with_for_update=True)
    if ticket is None:
        logger.warning("picked up: unknown ticket", extra={"order_id": order_id})
        return
    try:
        ticket.apply_action(TicketAction.PICK_UP)
    except UnsupportedStateTransition:
        # Delivery, ticket hazır olmadan teslim almaya izin vermez; olursa veri bozulmasın.
        logger.warning(
            "picked up: ticket not ready", extra={"order_id": order_id, "state": ticket.state}
        )
