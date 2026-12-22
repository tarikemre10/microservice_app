"""Create, Cancel and Decline Order sagas (real Postgres; participant replies are faked)."""

import asyncio
from collections.abc import AsyncIterator
from datetime import timedelta
from typing import Any

import pytest
from fd_common import create_app
from fd_common.context import set_service_name
from fd_common.db import Database
from fd_common.messaging import Envelope, MessageKind, OutboxMessage, Outcome
from fd_common.testing import api_client, as_user, requires_postgres
from httpx import AsyncClient
from order_service.api import router
from order_service.config import Settings
from order_service.handlers import (
    OrderNotApprovedYet,
    consumer,
    kitchen_consumer,
    on_ticket_declined,
)
from order_service.models import Base, SagaInstance
from order_service.saga import saga_manager
from order_service.saga.timeouts import SagaTimeoutWatcher
from sqlalchemy import func, select, update

pytestmark = requires_postgres
BASE = "/api/orders"
CUSTOMER = as_user("c-1", "customer")
OK = Outcome.SUCCESS
FAIL = Outcome.FAILURE


@pytest.fixture
async def ctx() -> AsyncIterator[tuple[AsyncClient, Database]]:
    set_service_name("order")
    app = create_app(Settings(DATABASE_URL=None, KAFKA_BOOTSTRAP_SERVERS=None), routers=[router])
    async with api_client(app, Base.metadata) as (client, db):
        consumer.attach_db(db)
        kitchen_consumer.attach_db(db)
        await consumer.handle(
            Envelope(
                type="RestaurantCreated",
                kind=MessageKind.EVENT,
                source="restaurant",
                payload={
                    "restaurantId": "r-1",
                    "ownerUserId": "owner-1",
                    "name": "Lezzet Durağı",
                    "address": "Davutpaşa",
                    "minimumOrderAmount": "100.00",
                    "menu": [{"id": "m-1", "name": "Lahmacun", "price": "90.50"}],
                },
            )
        )
        yield client, db


# --- helpers ---


async def messages(db: Database, kind: str) -> list[Envelope]:
    async with db.session_factory() as session:
        rows = await session.scalars(
            select(OutboxMessage).where(OutboxMessage.kind == kind).order_by(OutboxMessage.id)
        )
        return [Envelope.model_validate(r.value) for r in rows]


async def command_types(db: Database) -> list[str]:
    return [m.type for m in await messages(db, "command")]


async def event_types(db: Database) -> list[str]:
    return [m.type for m in await messages(db, "event")]


async def answer(
    db: Database, expected: str, outcome: Outcome = OK, payload: dict[str, Any] | None = None
) -> Envelope:
    """Checks the saga's last sent command and replies on behalf of the participant."""
    command = (await messages(db, "command"))[-1]
    assert command.type == expected
    reply = Envelope(
        type=f"{command.type}Reply",
        kind=MessageKind.REPLY,
        source="participant",
        payload=payload or {},
        saga_id=command.saga_id,
        outcome=outcome,
    )
    assert await consumer.handle(reply)
    return command


def reason(value: str) -> dict[str, str]:
    return {"reason": value}


async def place_order(client: AsyncClient, card: str = "4111111111111111") -> str:
    body = {
        "restaurant_id": "r-1",
        "line_items": [{"menu_item_id": "m-1", "quantity": 2}],
        "delivery_address": "Yıldız Kampüsü",
        "card_number": card,
    }
    response = await client.post(BASE, json=body, headers=CUSTOMER)
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def order(client: AsyncClient, order_id: str) -> dict[str, Any]:
    return (await client.get(f"{BASE}/{order_id}", headers=CUSTOMER)).json()


async def sagas(db: Database) -> list[SagaInstance]:
    async with db.session_factory() as session:
        return list(
            (await session.scalars(select(SagaInstance).order_by(SagaInstance.created_at))).all()
        )


async def approved_order(client: AsyncClient, db: Database) -> str:
    order_id = await place_order(client)
    await answer(db, "VerifyConsumer")
    await answer(db, "CreateTicket", payload={"ticketId": order_id})
    await answer(db, "AuthorizeCard")
    await answer(db, "ApproveTicket")
    return order_id


# --- Create Order Saga ---


async def test_happy_path_approves_order(ctx) -> None:
    """Consumer verified, ticket created, card authorized, order APPROVED."""
    client, db = ctx
    order_id = await place_order(client)
    assert (await order(client, order_id))["state"] == "APPROVAL_PENDING"

    verify = await answer(db, "VerifyConsumer")
    assert verify.payload == {"consumerId": "c-1", "orderId": order_id}
    assert verify.reply_to == "order.saga-replies"
    create = await answer(db, "CreateTicket", payload={"ticketId": order_id})
    assert create.payload["lineItems"] == [{"menuItemId": "m-1", "name": "Lahmacun", "quantity": 2}]
    authorize = await answer(db, "AuthorizeCard")
    assert authorize.payload == {
        "orderId": order_id,
        "consumerId": "c-1",
        "amount": "181.00",
        "cardLast4": "1111",
    }
    assert (await order(client, order_id))["state"] == "APPROVAL_PENDING"
    await answer(db, "ApproveTicket")

    assert (await order(client, order_id))["state"] == "APPROVED"
    assert await event_types(db) == ["OrderCreated", "OrderApproved"]
    [saga] = await sagas(db)
    assert (saga.saga_type, saga.state, saga.expected_reply) == ("CREATE_ORDER", "COMPLETED", None)
    # All commands carry the same saga_id.
    assert {c.saga_id for c in await messages(db, "command")} == {saga.id}


async def test_unknown_consumer_rejects_order(ctx) -> None:
    client, db = ctx
    order_id = await place_order(client)
    await answer(db, "VerifyConsumer", FAIL, reason("CONSUMER_NOT_FOUND"))
    body = await order(client, order_id)
    assert (body["state"], body["rejection_reason"]) == ("REJECTED", "CONSUMER_NOT_FOUND")
    assert await command_types(db) == ["VerifyConsumer"]  # later steps are never reached
    rejected = (await messages(db, "event"))[-1]
    assert (rejected.type, rejected.payload) == (
        "OrderRejected",
        {"orderId": order_id, "reason": "CONSUMER_NOT_FOUND"},
    )
    assert (await sagas(db))[0].state == "COMPENSATED"


async def test_ticket_failure_rejects_without_reject_ticket(ctx) -> None:
    client, db = ctx
    order_id = await place_order(client)
    await answer(db, "VerifyConsumer")
    await answer(db, "CreateTicket", FAIL, reason("RESTAURANT_NOT_FOUND"))
    assert (await order(client, order_id))["state"] == "REJECTED"
    # The failed step did not complete, so its compensation (RejectTicket) is not sent.
    assert await command_types(db) == ["VerifyConsumer", "CreateTicket"]


async def test_declined_card_compensates(ctx) -> None:
    """Pivot fails -> RejectTicket -> order REJECTED."""
    client, db = ctx
    order_id = await place_order(client, card="4000 0000 0000 0002")
    await answer(db, "VerifyConsumer")
    await answer(db, "CreateTicket", payload={"ticketId": order_id})
    await answer(db, "AuthorizeCard", FAIL, reason("CARD_DECLINED"))
    # The order still waits until the ticket is rolled back.
    assert (await order(client, order_id))["state"] == "APPROVAL_PENDING"
    reject = await answer(db, "RejectTicket")
    assert reject.payload == {"orderId": order_id}
    body = await order(client, order_id)
    assert (body["state"], body["rejection_reason"]) == ("REJECTED", "CARD_DECLINED")
    assert await event_types(db) == ["OrderCreated", "OrderRejected"]
    assert (await sagas(db))[0].state == "COMPENSATED"


async def test_unexpected_and_duplicate_replies_are_ignored(ctx) -> None:
    client, db = ctx
    order_id = await place_order(client)
    verify = await answer(db, "VerifyConsumer")
    # The same reply arrives again with a new message_id: the saga does not advance twice.
    duplicate = Envelope(
        type="VerifyConsumerReply",
        kind=MessageKind.REPLY,
        source="consumer",
        saga_id=verify.saga_id,
        outcome=OK,
    )
    await consumer.handle(duplicate)
    # Reply for an unknown saga
    await consumer.handle(duplicate.model_copy(update={"message_id": "x", "saga_id": "nope"}))
    assert await command_types(db) == ["VerifyConsumer", "CreateTicket"]
    assert (await order(client, order_id))["state"] == "APPROVAL_PENDING"


async def test_retriable_step_failure_marks_saga_failed(ctx) -> None:
    client, db = ctx
    order_id = await place_order(client)
    await answer(db, "VerifyConsumer")
    await answer(db, "CreateTicket", payload={"ticketId": order_id})
    await answer(db, "AuthorizeCard")
    await answer(db, "ApproveTicket", FAIL, reason("INVALID_TICKET_STATE"))
    # Past the pivot: no rollback, marked FAILED for manual intervention.
    assert (await order(client, order_id))["state"] == "APPROVAL_PENDING"
    [saga] = await sagas(db)
    assert (saga.state, saga.failure_reason) == ("FAILED", "INVALID_TICKET_STATE")


async def test_compensation_failure_marks_saga_failed(ctx) -> None:
    client, db = ctx
    order_id = await place_order(client)
    await answer(db, "VerifyConsumer")
    await answer(db, "CreateTicket", payload={"ticketId": order_id})
    await answer(db, "AuthorizeCard", FAIL, reason("CARD_DECLINED"))
    await answer(db, "RejectTicket", FAIL, reason("INVALID_TICKET_STATE"))
    assert (await sagas(db))[0].state == "FAILED"
    assert (await order(client, order_id))["state"] == "APPROVAL_PENDING"


# --- Cancel Order Saga ---


async def test_cancel_order(ctx) -> None:
    """CANCEL_PENDING -> ticket cancelled -> payment reversed -> CANCELLED."""
    client, db = ctx
    order_id = await approved_order(client, db)
    response = await client.post(f"{BASE}/{order_id}/cancel", headers=CUSTOMER)
    assert response.status_code == 202
    assert response.json()["state"] == "CANCEL_PENDING"
    # Semantic lock: a second cancellation is rejected while cancelling.
    assert (await client.post(f"{BASE}/{order_id}/cancel", headers=CUSTOMER)).status_code == 409

    await answer(db, "BeginCancelTicket")
    await answer(db, "ReverseAuthorization")
    assert (await order(client, order_id))["state"] == "CANCEL_PENDING"
    await answer(db, "ConfirmCancelTicket")
    assert (await order(client, order_id))["state"] == "CANCELLED"
    assert await event_types(db) == ["OrderCreated", "OrderApproved", "OrderCancelled"]
    cancel_saga = (await sagas(db))[-1]
    assert (cancel_saga.saga_type, cancel_saga.state) == ("CANCEL_ORDER", "COMPLETED")


async def test_late_cancel_is_rejected(ctx) -> None:
    """Restaurant accepted -> pivot fails -> order back to APPROVED with a visible reason."""
    client, db = ctx
    order_id = await approved_order(client, db)
    await client.post(f"{BASE}/{order_id}/cancel", headers=CUSTOMER)
    await answer(db, "BeginCancelTicket", FAIL, reason("TICKET_ALREADY_ACCEPTED"))
    body = await order(client, order_id)
    assert (body["state"], body["cancel_rejection_reason"]) == (
        "APPROVED",
        "TICKET_ALREADY_ACCEPTED",
    )
    assert "ReverseAuthorization" not in await command_types(db)
    assert (await sagas(db))[-1].state == "COMPENSATED"
    # A new cancellation attempt is possible and clears the old reason.
    retry = await client.post(f"{BASE}/{order_id}/cancel", headers=CUSTOMER)
    assert retry.status_code == 202
    assert retry.json()["cancel_rejection_reason"] is None


async def test_only_approved_order_can_be_cancelled(ctx) -> None:
    client, db = ctx
    order_id = await place_order(client)  # APPROVAL_PENDING
    response = await client.post(f"{BASE}/{order_id}/cancel", headers=CUSTOMER)
    assert response.status_code == 409
    assert len(await sagas(db)) == 1  # only the Create Order Saga


async def test_cancel_requires_owner(ctx) -> None:
    client, db = ctx
    order_id = await approved_order(client, db)
    url = f"{BASE}/{order_id}/cancel"
    assert (await client.post(url)).status_code == 401
    assert (await client.post(url, headers=as_user("c-2", "customer"))).status_code == 404
    assert (await order(client, order_id))["state"] == "APPROVED"


# --- timeouts ---


async def expire(db: Database) -> None:
    """Pretends the pending reply's deadline has passed."""
    async with db.session_factory() as session, session.begin():
        await session.execute(
            update(SagaInstance)
            .where(SagaInstance.deadline_at.is_not(None))
            .values(deadline_at=func.now() - timedelta(seconds=1))
        )


def watcher(db: Database) -> SagaTimeoutWatcher:
    return SagaTimeoutWatcher(db, saga_manager)


async def test_command_sets_a_deadline_and_nothing_happens_before_it(ctx) -> None:
    client, db = ctx
    await place_order(client)
    [saga] = await sagas(db)
    assert saga.deadline_at is not None
    assert await watcher(db).check_once() == 0
    assert await command_types(db) == ["VerifyConsumer"]


async def test_verify_consumer_timeout_rejects_order(ctx) -> None:
    client, db = ctx
    order_id = await place_order(client)
    await expire(db)
    assert await watcher(db).check_once() == 1
    body = await order(client, order_id)
    assert (body["state"], body["rejection_reason"]) == ("REJECTED", "SAGA_TIMEOUT")
    [saga] = await sagas(db)
    assert (saga.state, saga.deadline_at, saga.timeouts) == ("COMPENSATED", None, 1)


async def test_create_ticket_timeout_compensates_from_the_timed_out_step(ctx) -> None:
    client, db = ctx
    order_id = await place_order(client)
    await answer(db, "VerifyConsumer")
    await expire(db)
    await watcher(db).check_once()
    # CreateTicket may have been processed: its compensation (RejectTicket) is sent too.
    assert await command_types(db) == ["VerifyConsumer", "CreateTicket", "RejectTicket"]
    await answer(db, "RejectTicket")
    body = await order(client, order_id)
    assert (body["state"], body["rejection_reason"]) == ("REJECTED", "SAGA_TIMEOUT")


async def test_authorize_card_timeout_reverses_authorization_then_rejects_ticket(ctx) -> None:
    client, db = ctx
    order_id = await place_order(client)
    await answer(db, "VerifyConsumer")
    await answer(db, "CreateTicket", payload={"ticketId": order_id})
    await expire(db)
    await watcher(db).check_once()
    reverse = await answer(db, "ReverseAuthorization")
    assert reverse.payload == {"orderId": order_id}
    await answer(db, "RejectTicket")
    assert (await order(client, order_id))["state"] == "REJECTED"
    assert await event_types(db) == ["OrderCreated", "OrderRejected"]


async def test_retriable_step_timeout_resends_the_command(ctx) -> None:
    client, db = ctx
    order_id = await place_order(client)
    await answer(db, "VerifyConsumer")
    await answer(db, "CreateTicket", payload={"ticketId": order_id})
    await answer(db, "AuthorizeCard")
    await expire(db)
    await watcher(db).check_once()
    assert (await command_types(db))[-2:] == ["ApproveTicket", "ApproveTicket"]
    assert (await sagas(db))[0].timeouts == 1
    await answer(db, "ApproveTicket")
    assert (await order(client, order_id))["state"] == "APPROVED"


async def test_compensation_timeout_resends_the_compensation(ctx) -> None:
    client, db = ctx
    order_id = await place_order(client, card="4000000000000002")
    await answer(db, "VerifyConsumer")
    await answer(db, "CreateTicket", payload={"ticketId": order_id})
    await answer(db, "AuthorizeCard", FAIL, reason("CARD_DECLINED"))
    await expire(db)
    await watcher(db).check_once()
    assert (await command_types(db))[-2:] == ["RejectTicket", "RejectTicket"]
    await answer(db, "RejectTicket")
    body = await order(client, order_id)
    # The original reason is kept: the timeout happened during rollback, the reason is card
    # declined.
    assert (body["state"], body["rejection_reason"]) == ("REJECTED", "CARD_DECLINED")


async def test_late_reply_after_timeout_is_ignored(ctx) -> None:
    client, db = ctx
    order_id = await place_order(client)
    await answer(db, "VerifyConsumer")
    create = (await messages(db, "command"))[-1]
    await expire(db)
    await watcher(db).check_once()
    late = Envelope(
        type="CreateTicketReply",
        kind=MessageKind.REPLY,
        source="kitchen",
        saga_id=create.saga_id,
        outcome=OK,
    )
    await consumer.handle(late)
    [saga] = await sagas(db)
    assert (saga.compensating, saga.expected_reply) == (True, "RejectTicketReply")
    assert (await order(client, order_id))["state"] == "APPROVAL_PENDING"


async def test_two_watchers_do_not_handle_the_same_saga_twice(ctx) -> None:
    client, db = ctx
    await place_order(client)
    await answer(db, "VerifyConsumer")
    await expire(db)
    handled = await asyncio.gather(watcher(db).check_once(), watcher(db).check_once())
    assert sorted(handled) == [0, 1]
    assert (await command_types(db)).count("RejectTicket") == 1


# --- Decline Order Saga (restaurant declined) ---


def ticket_declined(order_id: str, why: str = "OUT_OF_STOCK") -> Envelope:
    payload = {"orderId": order_id, "restaurantId": "r-1", "reason": why}
    return Envelope(
        type="TicketDeclined", kind=MessageKind.EVENT, source="kitchen", payload=payload
    )


async def test_restaurant_decline_cancels_order(ctx) -> None:
    """TicketDeclined -> CANCEL_PENDING -> payment reversed -> CANCELLED with the reason."""
    client, db = ctx
    order_id = await approved_order(client, db)
    event = ticket_declined(order_id)
    assert await kitchen_consumer.handle(event)
    assert (await order(client, order_id))["state"] == "CANCEL_PENDING"
    # Semantic lock: the customer cannot start a cancel meanwhile.
    assert (await client.post(f"{BASE}/{order_id}/cancel", headers=CUSTOMER)).status_code == 409
    await answer(db, "ReverseAuthorization")
    body = await order(client, order_id)
    assert (body["state"], body["decline_reason"]) == ("CANCELLED", "OUT_OF_STOCK")
    cancelled = (await messages(db, "event"))[-1]
    assert (cancelled.type, cancelled.payload["declineReason"]) == (
        "OrderCancelled",
        "OUT_OF_STOCK",
    )
    decline_saga = (await sagas(db))[-1]
    assert (decline_saga.saga_type, decline_saga.state) == ("DECLINE_ORDER", "COMPLETED")
    # The same event again is skipped by the idempotent consumer.
    assert not await kitchen_consumer.handle(event)


async def test_decline_waits_until_order_is_approved(ctx) -> None:
    """TicketDeclined can arrive before ApproveTicketReply: retried as a transient error."""
    client, db = ctx
    order_id = await place_order(client)
    await answer(db, "VerifyConsumer")
    await answer(db, "CreateTicket", payload={"ticketId": order_id})
    await answer(db, "AuthorizeCard")
    async with db.session_factory() as session:
        with pytest.raises(OrderNotApprovedYet):
            await on_ticket_declined(session, ticket_declined(order_id))
    assert kitchen_consumer.is_transient(OrderNotApprovedYet(order_id))
    await answer(db, "ApproveTicket")
    assert await kitchen_consumer.handle(ticket_declined(order_id))
    assert (await command_types(db))[-1] == "ReverseAuthorization"


async def test_decline_skipped_while_customer_cancels(ctx) -> None:
    """The customer's cancel saga is already running: Kitchen lets it finish, Order skips."""
    client, db = ctx
    order_id = await approved_order(client, db)
    await client.post(f"{BASE}/{order_id}/cancel", headers=CUSTOMER)
    assert await kitchen_consumer.handle(ticket_declined(order_id))
    assert [s.saga_type for s in await sagas(db)] == ["CREATE_ORDER", "CANCEL_ORDER"]
    await answer(db, "BeginCancelTicket")  # Kitchen: ticket already declined -> SUCCESS
    await answer(db, "ReverseAuthorization")
    await answer(db, "ConfirmCancelTicket")
    body = await order(client, order_id)
    assert (body["state"], body["decline_reason"]) == ("CANCELLED", None)
