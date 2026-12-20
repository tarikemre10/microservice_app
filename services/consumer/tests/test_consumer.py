"""Consumer servisi: mesaj karşılayıcıları (Kafka'sız, gerçek Postgres) ve API."""

from collections.abc import AsyncIterator

import pytest
from consumer_service.api import router
from consumer_service.config import Settings
from consumer_service.handlers import CONSUMER_NOT_FOUND, CONSUMER_SUSPENDED, consumer
from consumer_service.models import Base, Consumer
from fd_common import create_app
from fd_common.context import set_service_name
from fd_common.db import Database
from fd_common.messaging import Envelope, MessageKind, OutboxMessage, Outcome
from fd_common.testing import api_client, as_user, requires_postgres
from httpx import AsyncClient
from sqlalchemy import select, update

pytestmark = requires_postgres


@pytest.fixture
async def ctx() -> AsyncIterator[tuple[AsyncClient, Database]]:
    set_service_name("consumer")
    app = create_app(Settings(DATABASE_URL=None, KAFKA_BOOTSTRAP_SERVERS=None), routers=[router])
    async with api_client(app, Base.metadata) as (client, db):
        consumer.attach_db(db)
        yield client, db


def user_registered(user_id: str, role: str = "customer") -> Envelope:
    return Envelope(
        type="UserRegistered",
        kind=MessageKind.EVENT,
        source="auth",
        payload={"userId": user_id, "role": role, "name": "Ayşe", "email": "ayse@example.com"},
    )


def verify_consumer(consumer_id: str) -> Envelope:
    return Envelope(
        type="VerifyConsumer",
        kind=MessageKind.COMMAND,
        source="order",
        payload={"consumerId": consumer_id, "orderId": "o-1"},
        saga_id="saga-1",
        reply_to="order.saga-replies",
    )


async def replies(db: Database) -> list[OutboxMessage]:
    async with db.session_factory() as session:
        return list((await session.scalars(select(OutboxMessage))).all())


async def test_customer_registration_creates_profile_once(ctx) -> None:
    _, db = ctx
    event = user_registered("c-1")
    assert await consumer.handle(event)
    assert not await consumer.handle(event)  # aynı mesaj tekrar gelirse atlanır
    # Farklı message_id ile aynı kullanıcı gelse de tek profil kalır.
    assert await consumer.handle(user_registered("c-1"))
    async with db.session_factory() as session:
        profiles = (await session.scalars(select(Consumer))).all()
    assert [(p.id, p.name, p.active) for p in profiles] == [("c-1", "Ayşe", True)]


@pytest.mark.parametrize("role", ["restaurant", "courier"])
async def test_other_roles_get_no_profile(ctx, role) -> None:
    _, db = ctx
    await consumer.handle(user_registered("u-1", role))
    async with db.session_factory() as session:
        assert await session.get(Consumer, "u-1") is None


async def test_verify_consumer_success(ctx) -> None:
    _, db = ctx
    await consumer.handle(user_registered("c-1"))
    await consumer.handle(verify_consumer("c-1"))
    [reply] = await replies(db)
    assert reply.topic == "order.saga-replies"
    assert reply.key == "saga-1"
    envelope = Envelope.model_validate(reply.value)
    assert envelope.type == "VerifyConsumerReply"
    assert envelope.kind is MessageKind.REPLY
    assert envelope.saga_id == "saga-1"
    assert envelope.outcome is Outcome.SUCCESS


async def test_verify_unknown_consumer_fails(ctx) -> None:
    _, db = ctx
    await consumer.handle(verify_consumer("nobody"))
    [reply] = await replies(db)
    envelope = Envelope.model_validate(reply.value)
    assert envelope.outcome is Outcome.FAILURE
    assert envelope.payload == {"reason": CONSUMER_NOT_FOUND}


async def test_verify_suspended_consumer_fails(ctx) -> None:
    _, db = ctx
    await consumer.handle(user_registered("c-1"))
    async with db.session_factory() as session, session.begin():
        await session.execute(update(Consumer).values(active=False))
    await consumer.handle(verify_consumer("c-1"))
    [reply] = await replies(db)
    envelope = Envelope.model_validate(reply.value)
    assert envelope.outcome is Outcome.FAILURE
    assert envelope.payload == {"reason": CONSUMER_SUSPENDED}


async def test_me_endpoint(ctx) -> None:
    client, _ = ctx
    url = "/api/consumers/me"
    customer = as_user("c-1", "customer")
    assert (await client.get(url)).status_code == 401
    assert (await client.get(url, headers=as_user("r", "courier"))).status_code == 403
    # Profil henüz yok (event işlenmedi) → 404
    assert (await client.get(url, headers=customer)).status_code == 404
    await consumer.handle(user_registered("c-1"))
    response = await client.get(url, headers=customer)
    assert response.status_code == 200
    assert response.json() == {
        "id": "c-1",
        "name": "Ayşe",
        "email": "ayse@example.com",
        "active": True,
    }
