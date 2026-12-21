"""Create Order ve Cancel Order sagaları (gerçek Postgres; katılımcı cevapları elle üretilir)."""

from collections.abc import AsyncIterator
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
from order_service.handlers import consumer
from order_service.models import Base, SagaInstance
from sqlalchemy import select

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


# --------------------------------------------------------------------------- yardımcılar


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
    """Saga'nın son gönderdiği komutu doğrular ve katılımcı adına cevaplar."""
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


# --------------------------------------------------------------------------- Create Order Saga


async def test_happy_path_approves_order(ctx) -> None:
    """S1: müşteri doğrulanır, ticket açılır, kart yetkilendirilir, sipariş APPROVED."""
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
    # Bütün komutlar aynı saga_id'yi taşır.
    assert {c.saga_id for c in await messages(db, "command")} == {saga.id}


async def test_unknown_consumer_rejects_order(ctx) -> None:
    client, db = ctx
    order_id = await place_order(client)
    await answer(db, "VerifyConsumer", FAIL, reason("CONSUMER_NOT_FOUND"))
    body = await order(client, order_id)
    assert (body["state"], body["rejection_reason"]) == ("REJECTED", "CONSUMER_NOT_FOUND")
    assert await command_types(db) == ["VerifyConsumer"]  # sonraki adımlara hiç geçilmez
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
    # Başarısız adım tamamlanmadığı için compensation'ı (RejectTicket) gönderilmez.
    assert await command_types(db) == ["VerifyConsumer", "CreateTicket"]


async def test_declined_card_compensates(ctx) -> None:
    """S2: pivot başarısız → RejectTicket → sipariş REJECTED."""
    client, db = ctx
    order_id = await place_order(client, card="4000 0000 0000 0002")
    await answer(db, "VerifyConsumer")
    await answer(db, "CreateTicket", payload={"ticketId": order_id})
    await answer(db, "AuthorizeCard", FAIL, reason("CARD_DECLINED"))
    # Ticket geri alınana kadar sipariş hâlâ bekler.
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
    # Aynı cevap yeni bir message_id ile tekrar geldi: saga ikinci kez ilerlemez.
    duplicate = Envelope(
        type="VerifyConsumerReply",
        kind=MessageKind.REPLY,
        source="consumer",
        saga_id=verify.saga_id,
        outcome=OK,
    )
    await consumer.handle(duplicate)
    # Bilinmeyen saga'ya gelen cevap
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
    # Pivot geçildi: geri sarılmaz, elle müdahale için FAILED olarak işaretlenir.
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


# --------------------------------------------------------------------------- Cancel Order Saga


async def test_cancel_order(ctx) -> None:
    """S5: CANCEL_PENDING → ticket iptali → ödeme geri alınır → CANCELLED."""
    client, db = ctx
    order_id = await approved_order(client, db)
    response = await client.post(f"{BASE}/{order_id}/cancel", headers=CUSTOMER)
    assert response.status_code == 202
    assert response.json()["state"] == "CANCEL_PENDING"
    # Semantic lock: iptal sürerken ikinci iptal reddedilir.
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
    """S6: restoran kabul etmiş → pivot başarısız → sipariş APPROVED'a döner, neden görünür."""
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
    # Yeni bir iptal denemesi mümkündür ve eski nedeni temizler.
    retry = await client.post(f"{BASE}/{order_id}/cancel", headers=CUSTOMER)
    assert retry.status_code == 202
    assert retry.json()["cancel_rejection_reason"] is None


async def test_only_approved_order_can_be_cancelled(ctx) -> None:
    client, db = ctx
    order_id = await place_order(client)  # APPROVAL_PENDING
    response = await client.post(f"{BASE}/{order_id}/cancel", headers=CUSTOMER)
    assert response.status_code == 409
    assert len(await sagas(db)) == 1  # yalnızca Create Order Saga


async def test_cancel_requires_owner(ctx) -> None:
    client, db = ctx
    order_id = await approved_order(client, db)
    url = f"{BASE}/{order_id}/cancel"
    assert (await client.post(url)).status_code == 401
    assert (await client.post(url, headers=as_user("c-2", "customer"))).status_code == 404
    assert (await order(client, order_id))["state"] == "APPROVED"
