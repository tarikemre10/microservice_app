"""Mesajlaşma entegrasyon testleri: compose'daki Postgres (15432) ve Kafka'yı (9094) kullanır.

Altyapı kapalıysa atlanır. Her test geçici bir veritabanı ve rastgele adlı topic'ler açıp siler.
"""

import asyncio
import os
import socket
import uuid
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from aiokafka import AIOKafkaConsumer
from aiokafka.admin import AIOKafkaAdminClient, NewTopic
from fd_common.context import request_id_var, set_service_name
from fd_common.db import Base, Database
from fd_common.messaging import (
    Envelope,
    MessageConsumer,
    OutboxMessage,
    OutboxPublisher,
    Outcome,
    ProcessedMessage,
    publish_event,
    reply,
    send_command,
)
from fd_common.messaging.kafka import create_producer
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine


def _env() -> dict[str, str]:
    values = dict(os.environ)
    env_file = Path(__file__).resolve().parents[3] / ".env"
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                values.setdefault(k.strip(), v.strip())
    return values


ENV = _env()
PG_PORT = int(ENV.get("POSTGRES_PORT", "15432"))
KAFKA = f"localhost:{ENV.get('KAFKA_EXTERNAL_PORT', '9094')}"


def _reachable(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("localhost", port)) == 0


pytestmark = pytest.mark.skipif(
    not (
        "POSTGRES_PASSWORD" in ENV
        and _reachable(PG_PORT)
        and _reachable(int(KAFKA.rsplit(":", 1)[1]))
    ),
    reason="compose altyapısı (Postgres + Kafka) çalışmıyor",
)


def _pg_url(db: str) -> str:
    return f"postgresql+asyncpg://postgres:{ENV['POSTGRES_PASSWORD']}@localhost:{PG_PORT}/{db}"


# --------------------------------------------------------------------------- fixtures


@pytest.fixture
async def db() -> AsyncIterator[Database]:
    name = f"test_{uuid.uuid4().hex[:12]}"
    admin = create_async_engine(_pg_url("postgres"), isolation_level="AUTOCOMMIT")
    async with admin.connect() as conn:
        await conn.execute(text(f'CREATE DATABASE "{name}"'))
    database = Database(_pg_url(name))
    async with database.engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    try:
        yield database
    finally:
        await database.dispose()
        async with admin.connect() as conn:
            await conn.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))
        await admin.dispose()


@pytest.fixture
async def topics() -> AsyncIterator[list[str]]:
    names = [f"test.{uuid.uuid4().hex[:8]}.{i}" for i in range(2)]
    admin = AIOKafkaAdminClient(bootstrap_servers=KAFKA)
    await admin.start()
    await admin.create_topics([NewTopic(n, num_partitions=1, replication_factor=1) for n in names])
    try:
        yield names
    finally:
        await admin.delete_topics(names)
        await admin.close()


@pytest.fixture
async def producer():
    p = await create_producer(KAFKA)
    yield p
    await p.stop()


async def read_topic(topic: str, expected: int, wait_seconds: float = 15.0) -> list[Envelope]:
    """Topic'i baştan okur; `expected` mesaja ulaşınca ya da süre dolunca döner."""
    consumer = AIOKafkaConsumer(
        topic,
        bootstrap_servers=KAFKA,
        group_id=f"reader-{uuid.uuid4().hex[:6]}",
        auto_offset_reset="earliest",
    )
    await consumer.start()
    found: list[Envelope] = []
    try:
        deadline = asyncio.get_running_loop().time() + wait_seconds
        while len(found) < expected and asyncio.get_running_loop().time() < deadline:
            batch = await consumer.getmany(timeout_ms=500)
            for records in batch.values():
                found.extend(Envelope.from_bytes(r.value) for r in records)
        # Fazladan (tekrar) mesaj gelmediğinden emin olmak için kısa bir süre daha bekle.
        extra = await consumer.getmany(timeout_ms=1000)
        for records in extra.values():
            found.extend(Envelope.from_bytes(r.value) for r in records)
    finally:
        await consumer.stop()
    return found


# --------------------------------------------------------------------------- tests


async def test_only_committed_messages_reach_kafka(db, topics, producer) -> None:
    set_service_name("test")
    topic = topics[0]
    async with db.session_factory() as s, s.begin():
        publish_event(s, topic, "Committed", {"n": 1}, key="a")
    async with db.session_factory() as s:
        publish_event(s, topic, "RolledBack", {"n": 2}, key="a")
        await s.rollback()

    publisher = OutboxPublisher(db, producer, name=topic)
    assert await publisher.publish_pending() == 1

    messages = await read_topic(topic, expected=1)
    assert [m.type for m in messages] == ["Committed"]
    async with db.session_factory() as s:
        unpublished = await s.scalar(
            select(func.count()).where(OutboxMessage.published_at.is_(None))
        )
    assert unpublished == 0


async def test_duplicate_message_is_handled_once(db) -> None:
    consumer = MessageConsumer("dup-test", topics=[])
    calls: list[str] = []

    @consumer.on("Ping")
    async def on_ping(session: AsyncSession, env: Envelope) -> None:
        calls.append(env.message_id)

    consumer.attach_db(db)
    env = Envelope(type="Ping", kind="event", source="test")
    assert await consumer.handle(env) is True
    assert await consumer.handle(env) is False
    assert calls == [env.message_id]
    async with db.session_factory() as s:
        assert await s.scalar(select(func.count()).select_from(ProcessedMessage)) == 1


async def test_failing_handler_rolls_back_and_can_retry_later(db) -> None:
    consumer = MessageConsumer("fail-test", topics=[], max_attempts=2, retry_backoff=0)

    @consumer.on("Boom")
    async def boom(session: AsyncSession, env: Envelope) -> None:
        publish_event(session, "x", "SideEffect", {}, key="k")
        raise RuntimeError("boom")

    consumer.attach_db(db)
    assert await consumer.handle(Envelope(type="Boom", kind="event", source="t")) is False
    async with db.session_factory() as s:
        # Ne processed kaydı ne de outbox satırı kalmalı (transaction geri alındı).
        assert await s.scalar(select(func.count()).select_from(ProcessedMessage)) == 0
        assert await s.scalar(select(func.count()).select_from(OutboxMessage)) == 0


async def test_command_reply_roundtrip_keeps_saga_id_and_request_id(db, topics, producer) -> None:
    set_service_name("test")
    command_topic, reply_topic = topics
    seen_request_ids: list[str | None] = []

    participant = MessageConsumer(f"participant-{uuid.uuid4().hex[:6]}", [command_topic])

    @participant.on("DoWork")
    async def do_work(session: AsyncSession, cmd: Envelope) -> None:
        seen_request_ids.append(request_id_var.get())
        reply(session, cmd, Outcome.SUCCESS, {"result": cmd.payload["x"] * 2})

    publisher = OutboxPublisher(db, producer, name=command_topic, interval=0.1)
    await publisher.start()
    await participant.start(db, KAFKA)
    try:
        token = request_id_var.set("req-roundtrip")
        try:
            async with db.session_factory() as s, s.begin():
                send_command(
                    s, command_topic, "DoWork", {"x": 21}, saga_id="saga-7", reply_to=reply_topic
                )
        finally:
            request_id_var.reset(token)
        replies = await read_topic(reply_topic, expected=1, wait_seconds=30)
    finally:
        await participant.stop()
        await publisher.stop()

    assert len(replies) == 1
    rep = replies[0]
    assert rep.type == "DoWorkReply"
    assert rep.saga_id == "saga-7"
    assert rep.outcome is Outcome.SUCCESS
    assert rep.payload == {"result": 42}
    assert rep.request_id == "req-roundtrip"
    assert seen_request_ids == ["req-roundtrip"]


async def test_two_publishers_only_leader_publishes_in_order(db, topics, producer) -> None:
    set_service_name("test")
    topic = topics[0]
    async with db.session_factory() as s, s.begin():
        for i in range(50):
            publish_event(s, topic, "Seq", {"i": i}, key="same-aggregate")

    first = OutboxPublisher(db, producer, name=topic, interval=0.05, batch_size=10)
    second = OutboxPublisher(db, producer, name=topic, interval=0.05, batch_size=10)
    await first.start()
    await second.start()
    try:
        messages = await read_topic(topic, expected=50)
        assert first.is_leader != second.is_leader  # tam olarak biri lider
    finally:
        await first.stop()
        await second.stop()

    assert [m.payload["i"] for m in messages] == list(range(50))
