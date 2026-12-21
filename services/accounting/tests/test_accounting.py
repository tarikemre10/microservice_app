"""Accounting servisi: yetkilendirme simülasyonu, komutlar ve API (gerçek Postgres)."""

from collections.abc import AsyncIterator
from typing import Any

import pytest
from accounting_service.api import router
from accounting_service.config import Settings
from accounting_service.domain import CARD_DECLINED, PaymentState, authorize
from accounting_service.handlers import consumer
from accounting_service.models import Base, Payment
from fd_common import create_app
from fd_common.context import set_service_name
from fd_common.db import Database
from fd_common.messaging import Envelope, MessageKind, OutboxMessage, Outcome
from fd_common.testing import api_client, as_user, requires_postgres
from httpx import AsyncClient
from sqlalchemy import select

BASE = "/api/accounting/payments"


def test_authorize_rule() -> None:
    assert authorize("1111") == (PaymentState.AUTHORIZED, None)
    assert authorize("0002") == (PaymentState.DECLINED, CARD_DECLINED)


@pytest.fixture
async def ctx() -> AsyncIterator[tuple[AsyncClient, Database]]:
    set_service_name("accounting")
    app = create_app(Settings(DATABASE_URL=None, KAFKA_BOOTSTRAP_SERVERS=None), routers=[router])
    async with api_client(app, Base.metadata) as (client, db):
        consumer.attach_db(db)
        yield client, db


def command(type: str, order_id: str = "o-1", **payload: Any) -> Envelope:
    return Envelope(
        type=type,
        kind=MessageKind.COMMAND,
        source="order",
        payload={"orderId": order_id, **payload},
        saga_id=f"saga-{order_id}",
        reply_to="order.saga-replies",
    )


def authorize_card(card_last4: str = "1111", order_id: str = "o-1") -> Envelope:
    return command(
        "AuthorizeCard", order_id, consumerId="c-1", amount="206.00", cardLast4=card_last4
    )


async def replies(db: Database) -> list[Envelope]:
    async with db.session_factory() as session:
        rows = (await session.scalars(select(OutboxMessage).order_by(OutboxMessage.id))).all()
    return [Envelope.model_validate(r.value) for r in rows]


async def payment(db: Database, order_id: str = "o-1") -> Payment | None:
    async with db.session_factory() as session:
        return await session.get(Payment, order_id)


@requires_postgres
async def test_valid_card_is_authorized(ctx) -> None:
    _, db = ctx
    await consumer.handle(authorize_card("1111"))
    [reply] = await replies(db)
    assert (reply.type, reply.outcome, reply.saga_id) == (
        "AuthorizeCardReply",
        Outcome.SUCCESS,
        "saga-o-1",
    )
    stored = await payment(db)
    assert stored is not None
    assert (stored.state, str(stored.amount), stored.card_last4) == ("AUTHORIZED", "206.00", "1111")


@requires_postgres
async def test_declined_card(ctx) -> None:
    _, db = ctx
    await consumer.handle(authorize_card("0002"))
    [reply] = await replies(db)
    assert (reply.outcome, reply.payload) == (Outcome.FAILURE, {"reason": CARD_DECLINED})
    stored = await payment(db)
    assert stored is not None and stored.state == "DECLINED"


@requires_postgres
@pytest.mark.parametrize(
    ("card", "outcome"), [("1111", Outcome.SUCCESS), ("0002", Outcome.FAILURE)]
)
async def test_repeated_authorize_returns_stored_result(ctx, card, outcome) -> None:
    _, db = ctx
    await consumer.handle(authorize_card(card))
    # Aynı sipariş için tekrar gelen komut yeniden karar vermez (kart farklı olsa bile).
    await consumer.handle(authorize_card("1111" if card == "0002" else "0002"))
    assert [r.outcome for r in await replies(db)] == [outcome, outcome]


@requires_postgres
async def test_reverse_authorization(ctx) -> None:
    _, db = ctx
    await consumer.handle(authorize_card("1111"))
    await consumer.handle(command("ReverseAuthorization"))
    await consumer.handle(command("ReverseAuthorization"))  # tekrar → yine SUCCESS
    await consumer.handle(command("ReverseAuthorization", "o-unknown"))  # kayıt yok → SUCCESS
    assert [r.outcome for r in await replies(db)] == [Outcome.SUCCESS] * 4
    stored = await payment(db)
    assert stored is not None and stored.state == "REVERSED"


@requires_postgres
async def test_declined_payment_is_not_reversed(ctx) -> None:
    _, db = ctx
    await consumer.handle(authorize_card("0002"))
    await consumer.handle(command("ReverseAuthorization"))
    stored = await payment(db)
    assert stored is not None and stored.state == "DECLINED"


@requires_postgres
async def test_payment_api_ownership(ctx) -> None:
    client, _ = ctx
    await consumer.handle(authorize_card("1111"))
    url = f"{BASE}/o-1"
    assert (await client.get(url)).status_code == 401
    assert (await client.get(url, headers=as_user("r", "restaurant"))).status_code == 403
    assert (await client.get(url, headers=as_user("c-2", "customer"))).status_code == 404
    response = await client.get(url, headers=as_user("c-1", "customer"))
    assert response.status_code == 200
    body = response.json()
    assert (body["state"], body["amount"], body["card_last4"]) == ("AUTHORIZED", "206.00", "1111")
