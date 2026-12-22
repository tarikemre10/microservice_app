"""Kitchen: saga commands, event handlers and restaurant API (real Postgres)."""

import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fd_common import create_app
from fd_common.context import set_service_name
from fd_common.db import Database
from fd_common.messaging import Envelope, MessageKind, OutboxMessage, Outcome
from fd_common.testing import api_client, as_user, requires_postgres
from httpx import AsyncClient
from kitchen_service.api import router
from kitchen_service.config import Settings
from kitchen_service.handlers import (
    INVALID_TICKET_STATE,
    RESTAURANT_NOT_FOUND,
    TICKET_ALREADY_ACCEPTED,
    TICKET_NOT_FOUND,
    consumer,
)
from kitchen_service.models import Base, Ticket
from sqlalchemy import select

pytestmark = requires_postgres
BASE = "/api/kitchen/tickets"
OWNER = as_user("owner-1", "restaurant")
LINE_ITEMS = [
    {"menuItemId": "m-1", "name": "Lahmacun", "price": "90.50", "quantity": 2},
    {"menuItemId": "m-2", "name": "Ayran", "price": "25.00", "quantity": 1},
]


@pytest.fixture
async def ctx() -> AsyncIterator[tuple[AsyncClient, Database]]:
    set_service_name("kitchen")
    app = create_app(Settings(DATABASE_URL=None, KAFKA_BOOTSTRAP_SERVERS=None), routers=[router])
    async with api_client(app, Base.metadata) as (client, db):
        consumer.attach_db(db)
        yield client, db


def event(type: str, payload: dict[str, Any], source: str = "restaurant") -> Envelope:
    return Envelope(type=type, kind=MessageKind.EVENT, source=source, payload=payload)


def command(type: str, order_id: str = "o-1", **payload: Any) -> Envelope:
    return Envelope(
        type=type,
        kind=MessageKind.COMMAND,
        source="order",
        payload={"orderId": order_id, **payload},
        saga_id=f"saga-{order_id}",
        reply_to="order.saga-replies",
    )


def create_ticket(order_id: str = "o-1", restaurant_id: str = "r-1") -> Envelope:
    return command("CreateTicket", order_id, restaurantId=restaurant_id, lineItems=LINE_ITEMS)


async def restaurant(owner: str = "owner-1", restaurant_id: str = "r-1") -> None:
    payload = {"restaurantId": restaurant_id, "ownerUserId": owner, "name": "R"}
    assert await consumer.handle(event("RestaurantCreated", payload))


async def awaiting_ticket(order_id: str = "o-1") -> None:
    await consumer.handle(create_ticket(order_id))
    await consumer.handle(command("ApproveTicket", order_id))


async def outbox(db: Database, kind: str | None = None) -> list[Envelope]:
    async with db.session_factory() as session:
        query = select(OutboxMessage).order_by(OutboxMessage.id)
        if kind:
            query = query.where(OutboxMessage.kind == kind)
        rows = (await session.scalars(query)).all()
    return [Envelope.model_validate(r.value) for r in rows]


async def last_reply(db: Database) -> Envelope:
    return (await outbox(db, "reply"))[-1]


async def ticket_state(db: Database, order_id: str = "o-1") -> str:
    async with db.session_factory() as session:
        ticket = await session.get(Ticket, order_id)
        assert ticket is not None
        return ticket.state


def ready_by(minutes: int = 30) -> str:
    return (datetime.now(UTC) + timedelta(minutes=minutes)).isoformat()


# --- saga commands ---


async def test_create_ticket_replies_with_ticket_id(ctx) -> None:
    _, db = ctx
    await restaurant()
    await consumer.handle(create_ticket())
    reply = await last_reply(db)
    assert (reply.type, reply.outcome, reply.saga_id) == (
        "CreateTicketReply",
        Outcome.SUCCESS,
        "saga-o-1",
    )
    assert reply.payload == {"ticketId": "o-1"}
    assert await ticket_state(db) == "CREATE_PENDING"
    # The same command with a new message_id opens no second ticket and still returns SUCCESS.
    await consumer.handle(create_ticket())
    assert [r.outcome for r in await outbox(db, "reply")] == [Outcome.SUCCESS] * 2
    async with db.session_factory() as session:
        tickets = (await session.scalars(select(Ticket))).all()
        assert [(li.name, li.quantity) for li in tickets[0].line_items] == [
            ("Lahmacun", 2),
            ("Ayran", 1),
        ]
    assert len(tickets) == 1


async def test_create_ticket_for_unknown_restaurant_fails(ctx) -> None:
    _, db = ctx
    await consumer.handle(create_ticket(restaurant_id="r-unknown"))
    reply = await last_reply(db)
    assert reply.outcome is Outcome.FAILURE
    assert reply.payload == {"reason": RESTAURANT_NOT_FOUND}
    async with db.session_factory() as session:
        assert await session.get(Ticket, "o-1") is None


@pytest.mark.parametrize(
    ("command_type", "expected_state"),
    [("ApproveTicket", "AWAITING_ACCEPTANCE"), ("RejectTicket", "CREATE_REJECTED")],
)
async def test_approve_or_reject_is_idempotent(ctx, command_type, expected_state) -> None:
    _, db = ctx
    await restaurant()
    await consumer.handle(create_ticket())
    await consumer.handle(command(command_type))
    await consumer.handle(command(command_type))  # saga retried
    assert await ticket_state(db) == expected_state
    replies = await outbox(db, "reply")
    assert [(r.type, r.outcome) for r in replies[1:]] == [
        (f"{command_type}Reply", Outcome.SUCCESS)
    ] * 2


async def test_cancel_flow(ctx) -> None:
    _, db = ctx
    await restaurant()
    await awaiting_ticket()
    await consumer.handle(command("BeginCancelTicket"))
    assert await ticket_state(db) == "CANCEL_PENDING"
    await consumer.handle(command("ConfirmCancelTicket"))
    assert await ticket_state(db) == "CANCELLED"
    assert {r.outcome for r in await outbox(db, "reply")} == {Outcome.SUCCESS}


async def test_cannot_cancel_accepted_ticket(ctx) -> None:
    """The pivot step fails (late cancellation)."""
    client, db = ctx
    await restaurant()
    await awaiting_ticket()
    response = await client.post(f"{BASE}/o-1/accept", json={"ready_by": ready_by()}, headers=OWNER)
    assert response.status_code == 200
    await consumer.handle(command("BeginCancelTicket"))
    reply = await last_reply(db)
    assert reply.outcome is Outcome.FAILURE
    assert reply.payload == {"reason": TICKET_ALREADY_ACCEPTED}
    assert await ticket_state(db) == "ACCEPTED"


@pytest.mark.parametrize(
    ("setup", "command_type", "reason"),
    [
        (False, "ApproveTicket", TICKET_NOT_FOUND),
        (True, "ConfirmCancelTicket", INVALID_TICKET_STATE),  # approved before the cancel starts
        (True, "BeginCancelTicket", INVALID_TICKET_STATE),  # saga not finished yet
    ],
)
async def test_invalid_commands_fail(ctx, setup, command_type, reason) -> None:
    _, db = ctx
    await restaurant()
    if setup:
        await consumer.handle(create_ticket())
    await consumer.handle(command(command_type))
    reply = await last_reply(db)
    assert (reply.outcome, reply.payload) == (Outcome.FAILURE, {"reason": reason})


async def test_reject_ticket_without_ticket_succeeds(ctx) -> None:
    """Compensation is idempotent: if the ticket was never created (CreateTicket timeout/FAILURE)
    RejectTicket still returns SUCCESS; otherwise the saga would be FAILED and the order stuck.
    """
    _, db = ctx
    await consumer.handle(create_ticket(restaurant_id="r-unknown"))  # FAILURE, no ticket
    await consumer.handle(command("RejectTicket"))
    reply = await last_reply(db)
    assert (reply.type, reply.outcome) == ("RejectTicketReply", Outcome.SUCCESS)
    async with db.session_factory() as session:
        assert await session.get(Ticket, "o-1") is None


async def test_delivery_picked_up(ctx) -> None:
    client, db = ctx
    await restaurant()
    await awaiting_ticket()
    picked_up = event("DeliveryPickedUp", {"deliveryId": "d-1", "orderId": "o-1"}, "delivery")
    await consumer.handle(picked_up)  # ticket not ready -> skipped
    assert await ticket_state(db) == "AWAITING_ACCEPTANCE"
    await client.post(f"{BASE}/o-1/accept", json={"ready_by": ready_by()}, headers=OWNER)
    await client.post(f"{BASE}/o-1/preparing", headers=OWNER)
    await client.post(f"{BASE}/o-1/ready", headers=OWNER)
    await consumer.handle(
        event("DeliveryPickedUp", {"deliveryId": "d-1", "orderId": "o-1"}, "delivery")
    )
    assert await ticket_state(db) == "PICKED_UP"


# --- restaurant API ---


async def test_role_and_ownership(ctx) -> None:
    client, _ = ctx
    await restaurant()
    await restaurant(owner="owner-2", restaurant_id="r-2")
    await awaiting_ticket()
    assert (await client.get(BASE)).status_code == 401
    assert (await client.get(BASE, headers=as_user("c-1", "customer"))).status_code == 403
    other = as_user("owner-2", "restaurant")
    assert (await client.get(BASE, headers=other)).json() == []
    response = await client.post(f"{BASE}/o-1/accept", json={"ready_by": ready_by()}, headers=other)
    assert response.status_code == 404
    # Restaurant user without a restaurant
    assert (await client.get(BASE, headers=as_user("owner-3", "restaurant"))).json() == []


async def test_lifecycle_publishes_events(ctx) -> None:
    client, db = ctx
    await restaurant()
    await awaiting_ticket()
    when = ready_by(45)
    accepted = await client.post(f"{BASE}/o-1/accept", json={"ready_by": when}, headers=OWNER)
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["state"] == "ACCEPTED"
    assert datetime.fromisoformat(accepted.json()["ready_by"]) == datetime.fromisoformat(when)
    # Double click: no change, no second event
    again = await client.post(f"{BASE}/o-1/accept", json={"ready_by": ready_by(90)}, headers=OWNER)
    assert again.status_code == 200
    assert again.json()["ready_by"] == accepted.json()["ready_by"]
    assert (await client.post(f"{BASE}/o-1/preparing", headers=OWNER)).json()["state"] == (
        "PREPARING"
    )
    ready = await client.post(f"{BASE}/o-1/ready", headers=OWNER)
    assert ready.json()["state"] == "READY_FOR_PICKUP"

    events = await outbox(db, "event")
    assert [e.type for e in events] == [
        "TicketAccepted",
        "TicketPreparationStarted",
        "TicketReadyForPickup",
    ]
    assert events[0].payload["orderId"] == "o-1"
    assert events[0].payload["restaurantId"] == "r-1"
    assert datetime.fromisoformat(events[0].payload["readyBy"]) == datetime.fromisoformat(when)


async def test_out_of_order_step_returns_409(ctx) -> None:
    client, _ = ctx
    await restaurant()
    await awaiting_ticket()
    assert (await client.post(f"{BASE}/o-1/ready", headers=OWNER)).status_code == 409


async def test_cancel_pending_ticket_cannot_be_accepted(ctx) -> None:
    client, db = ctx
    await restaurant()
    await awaiting_ticket()
    await consumer.handle(command("BeginCancelTicket"))
    response = await client.post(f"{BASE}/o-1/accept", json={"ready_by": ready_by()}, headers=OWNER)
    assert response.status_code == 409
    assert await ticket_state(db) == "CANCEL_PENDING"
    assert await outbox(db, "event") == []


@pytest.mark.parametrize(
    "value",
    [
        (datetime.now(UTC) - timedelta(minutes=5)).isoformat(),  # past
        (datetime.now(UTC) + timedelta(hours=25)).isoformat(),  # too far ahead
        "2026-12-22T19:30:00",  # no time zone
    ],
)
async def test_invalid_ready_by(ctx, value) -> None:
    client, _ = ctx
    await restaurant()
    await awaiting_ticket()
    response = await client.post(f"{BASE}/o-1/accept", json={"ready_by": value}, headers=OWNER)
    assert response.status_code == 422


async def test_ticket_list_filters(ctx) -> None:
    client, _ = ctx
    await restaurant()
    await consumer.handle(create_ticket("o-pending"))  # saga running -> hidden
    await awaiting_ticket("o-1")
    await awaiting_ticket("o-2")
    await consumer.handle(create_ticket("o-rejected"))
    await consumer.handle(command("RejectTicket", "o-rejected"))  # hidden
    await client.post(f"{BASE}/o-2/accept", json={"ready_by": ready_by()}, headers=OWNER)

    listed = (await client.get(BASE, headers=OWNER)).json()
    assert [(t["id"], t["state"]) for t in listed] == [
        ("o-1", "AWAITING_ACCEPTANCE"),
        ("o-2", "ACCEPTED"),
    ]
    filtered = await client.get(BASE, params={"state": "ACCEPTED"}, headers=OWNER)
    assert [t["id"] for t in filtered.json()] == ["o-2"]
    hidden = await client.get(BASE, params={"state": "CREATE_PENDING"}, headers=OWNER)
    assert hidden.json() == []
    pending = await client.post(f"{BASE}/o-pending/preparing", headers=OWNER)
    assert pending.status_code == 404


@pytest.mark.parametrize("attempt", range(5))
async def test_accept_and_cancel_race_has_single_winner(ctx, attempt) -> None:
    """Row lock: if the accept and the cancel command arrive together, only one wins."""
    client, db = ctx
    await restaurant()
    await awaiting_ticket()
    accept, _ = await asyncio.gather(
        client.post(f"{BASE}/o-1/accept", json={"ready_by": ready_by()}, headers=OWNER),
        consumer.handle(command("BeginCancelTicket")),
    )
    cancel_reply = await last_reply(db)
    state = await ticket_state(db)
    if accept.status_code == 200:
        assert state == "ACCEPTED"
        assert cancel_reply.payload == {"reason": TICKET_ALREADY_ACCEPTED}
    else:
        assert accept.status_code == 409
        assert state == "CANCEL_PENDING"
        assert cancel_reply.outcome is Outcome.SUCCESS


# --- restaurant declines ---


async def test_decline_publishes_event_once(ctx) -> None:
    client, db = ctx
    await restaurant()
    await awaiting_ticket()
    body = {"reason": "OUT_OF_STOCK"}
    response = await client.post(f"{BASE}/o-1/decline", json=body, headers=OWNER)
    assert response.status_code == 200, response.text
    assert (response.json()["state"], response.json()["decline_reason"]) == (
        "DECLINED",
        "OUT_OF_STOCK",
    )
    # Double click: no change, no second event
    again = await client.post(f"{BASE}/o-1/decline", json={"reason": "TOO_BUSY"}, headers=OWNER)
    assert again.json()["decline_reason"] == "OUT_OF_STOCK"
    events = await outbox(db, "event")
    assert [(e.type, e.payload) for e in events] == [
        ("TicketDeclined", {"orderId": "o-1", "restaurantId": "r-1", "reason": "OUT_OF_STOCK"})
    ]
    # Declined tickets leave the active list but stay in the history filter.
    assert (await client.get(BASE, headers=OWNER)).json() == []
    history = await client.get(BASE, params={"state": "DECLINED"}, headers=OWNER)
    assert [t["id"] for t in history.json()] == ["o-1"]


async def test_decline_rules(ctx) -> None:
    client, db = ctx
    await restaurant()
    await restaurant(owner="owner-2", restaurant_id="r-2")
    await awaiting_ticket("o-1")
    await awaiting_ticket("o-2")
    await awaiting_ticket("o-3")
    body = {"reason": "TOO_BUSY"}
    await client.post(f"{BASE}/o-1/accept", json={"ready_by": ready_by()}, headers=OWNER)
    assert (await client.post(f"{BASE}/o-1/decline", json=body, headers=OWNER)).status_code == 409
    await consumer.handle(command("BeginCancelTicket", "o-2"))  # customer is cancelling
    assert (await client.post(f"{BASE}/o-2/decline", json=body, headers=OWNER)).status_code == 409
    other = as_user("owner-2", "restaurant")
    assert (await client.post(f"{BASE}/o-3/decline", json=body, headers=other)).status_code == 404
    bad = {"reason": "NO_REASON"}
    assert (await client.post(f"{BASE}/o-3/decline", json=bad, headers=OWNER)).status_code == 422
    assert await ticket_state(db, "o-3") == "AWAITING_ACCEPTANCE"


async def test_cancel_commands_succeed_on_declined_ticket(ctx) -> None:
    """The restaurant declined before the customer's cancel reached the ticket."""
    client, db = ctx
    await restaurant()
    await awaiting_ticket()
    await client.post(f"{BASE}/o-1/decline", json={"reason": "CLOSING"}, headers=OWNER)
    for command_type in ("BeginCancelTicket", "ConfirmCancelTicket"):
        await consumer.handle(command(command_type))
        reply = await last_reply(db)
        assert (reply.type, reply.outcome) == (f"{command_type}Reply", Outcome.SUCCESS)
    assert await ticket_state(db) == "DECLINED"
