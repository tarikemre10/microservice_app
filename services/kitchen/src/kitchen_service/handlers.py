"""Kitchen message handlers.

- `RestaurantCreated` (restaurant.events): copy of restaurant ownership.
- Saga commands (kitchen.commands): `CreateTicket`, `ApproveTicket`, `RejectTicket`,
  `BeginCancelTicket`, `ConfirmCancelTicket`. Each gets a reply on `order.saga-replies`.
- `DeliveryPickedUp` (delivery.events): the ticket becomes PICKED_UP.

Commands are idempotent at the business level too: if the ticket is already in the target
state SUCCESS is returned.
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

# FAILURE reasons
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


# --- saga commands ---


@consumer.on("CreateTicket")
async def on_create_ticket(session: AsyncSession, command: Envelope) -> None:
    """Create Order Saga step 3 (compensatable). Opens the ticket as CREATE_PENDING."""
    payload = command.payload
    order_id = payload["orderId"]
    if await session.get(Ticket, order_id) is None:  # a repeated command does not open a new ticket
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
    """Locks the ticket, applies the transition and reports the result to the saga."""
    order_id = command.payload["orderId"]
    # Row lock: if the restaurant accepts at the same time, one of them waits.
    ticket = await session.get(Ticket, order_id, with_for_update=True)
    if ticket is None and action is TicketAction.REJECT:
        # Compensation must be idempotent: if the ticket was never created (CreateTicket timed out,
        # returned FAILURE or went to the DLQ) there is nothing to undo. Returning FAILURE would
        # make the saga FAILED and leave the order stuck in APPROVAL_PENDING.
        logger.info("reject ticket: no ticket, nothing to compensate", extra={"order_id": order_id})
        reply(session, command, Outcome.SUCCESS, {"ticketId": order_id})
        return
    if (
        ticket is not None
        and ticket.ticket_state is TicketState.DECLINED
        and action in (TicketAction.BEGIN_CANCEL, TicketAction.CONFIRM_CANCEL)
    ):
        # The restaurant declined first: nothing left to cancel, so the customer's cancel saga
        # can finish (Order skips the TicketDeclined event because the order is already cancelling).
        logger.info("cancel ticket: already declined", extra={"order_id": order_id})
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


_register("ApproveTicket", TicketAction.APPROVE)  # Create Order Saga step 5 (retriable)
_register("RejectTicket", TicketAction.REJECT)  # compensation of step 3
_register("BeginCancelTicket", TicketAction.BEGIN_CANCEL)  # Cancel Order Saga pivot
_register("ConfirmCancelTicket", TicketAction.CONFIRM_CANCEL)  # Cancel Order Saga step 4


# --- delivery ---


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
        # Delivery does not allow pickup before the ticket is ready; guard against bad data anyway.
        logger.warning(
            "picked up: ticket not ready", extra={"order_id": order_id, "state": ticket.state}
        )
