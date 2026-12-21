"""Aşama 12: geçici hata ↔ kalıcı hata ayrımı ve dead letter topic (Kafka'sız, sahte producer)."""

from dataclasses import dataclass, field

import pytest
from fd_common.app import consumers_alive
from fd_common.messaging import BaseMessageConsumer, Envelope, MessageConsumer, MessageKind
from fd_common.messaging.consumer import DEAD_LETTER_TOPIC
from fd_common.messaging.envelope import headers_from_kafka, headers_to_kafka
from prometheus_client import REGISTRY
from sqlalchemy.exc import IntegrityError, OperationalError


@dataclass
class FakeRecord:
    value: bytes
    topic: str = "kitchen.commands"
    partition: int = 2
    offset: int = 41
    key: bytes | None = b"saga-1"
    headers: list = field(default_factory=lambda: headers_to_kafka({"traceparent": "00-x"}))


class FakeProducer:
    def __init__(self, fail_times: int = 0) -> None:
        self.fail_times = fail_times
        self.calls: list[dict] = []

    async def send_and_wait(self, topic, value, key=None, headers=None):
        self.calls.append({"topic": topic, "value": value, "key": key, "headers": headers})
        if len(self.calls) <= self.fail_times:
            raise ConnectionError("kafka yok")


class InlineConsumer(BaseMessageConsumer):
    def __init__(self) -> None:
        super().__init__("inline-dlq", [], retry_backoff=0, max_backoff=0)

    async def _process(self, envelope, handler) -> bool:
        await handler(None, envelope)
        return True


def event(type_: str = "CreateTicket") -> Envelope:
    return Envelope(type=type_, kind=MessageKind.COMMAND, source="order")


def count(result: str, type_: str) -> float:
    labels = {"consumer": "inline-dlq", "type": type_, "result": result}
    return REGISTRY.get_sample_value("messages_processed_total", labels) or 0.0


# --- geçici hata ----------------------------------------------------------------


async def test_transient_errors_are_retried_until_the_dependency_is_back() -> None:
    consumer = InlineConsumer()
    calls = 0

    @consumer.on("CreateTicket")
    async def handler(_session, _envelope) -> None:
        nonlocal calls
        calls += 1
        if calls <= 5:  # deneme hakkından (3) fazla: geçici hatalar sayılmaz
            raise ConnectionRefusedError("db kapalı")

    producer = FakeProducer()
    consumer.attach_producer(producer)
    assert await consumer.handle(event())
    assert calls == 6
    assert producer.calls == []  # DLQ'ya gitmedi


def test_postgres_consumer_classifies_connection_errors_as_transient() -> None:
    consumer = MessageConsumer("x", [])
    assert consumer.is_transient(OperationalError("SELECT 1", {}, Exception("gone")))
    assert consumer.is_transient(TimeoutError())
    assert not consumer.is_transient(IntegrityError("INSERT", {}, Exception("dup")))
    assert not consumer.is_transient(KeyError("orderId"))


# --- kalıcı hata → DLQ ------------------------------------------------------------


async def test_permanent_error_goes_to_dead_letter_topic_after_max_attempts() -> None:
    consumer = InlineConsumer()
    calls = 0

    @consumer.on("CreateTicket")
    async def handler(_session, _envelope) -> None:
        nonlocal calls
        calls += 1
        raise KeyError("restaurantId")

    producer = FakeProducer()
    consumer.attach_producer(producer)
    env = event()
    record = FakeRecord(value=env.to_bytes())
    before = count("dead_lettered", "CreateTicket")

    assert not await consumer.handle(
        env, headers_from_kafka(record.headers), topic=record.topic, record=record
    )
    assert calls == consumer.max_attempts
    (sent,) = producer.calls
    assert sent["topic"] == DEAD_LETTER_TOPIC
    assert sent["value"] == record.value  # orijinal baytlar
    assert sent["key"] == b"saga-1"
    headers = headers_from_kafka(sent["headers"])
    assert headers["traceparent"] == "00-x"  # orijinal header'lar korunur
    assert headers["dlq.consumer"] == "inline-dlq"
    assert headers["dlq.topic"] == "kitchen.commands"
    assert headers["dlq.partition"] == "2" and headers["dlq.offset"] == "41"
    assert headers["dlq.error"].startswith("KeyError")
    assert "dlq.failed_at" in headers
    assert count("dead_lettered", "CreateTicket") == before + 1


async def test_malformed_message_goes_straight_to_dead_letter_topic() -> None:
    consumer = InlineConsumer()
    producer = FakeProducer()
    consumer.attach_producer(producer)

    await consumer._process_record(FakeRecord(value=b"{not json"))
    (sent,) = producer.calls
    assert sent["value"] == b"{not json"
    assert headers_from_kafka(sent["headers"])["dlq.error"].startswith("MalformedMessage")


async def test_dead_letter_publish_is_retried_until_kafka_accepts_it() -> None:
    consumer = InlineConsumer()

    @consumer.on("CreateTicket")
    async def handler(_session, _envelope) -> None:
        raise ValueError("bozuk veri")

    producer = FakeProducer(fail_times=2)
    consumer.attach_producer(producer)
    # handle ancak mesaj DLQ'ya yazılınca döner; offset commit'i bundan sonra yapılır.
    await consumer.handle(event())
    assert len(producer.calls) == 3


# --- döngü ve readiness -------------------------------------------------------------


class FakeKafkaConsumer:
    def __init__(self, records: list[FakeRecord]) -> None:
        self.records = records
        self.commits: list = []

    def __aiter__(self):
        return self._iter()

    async def _iter(self):
        for record in self.records:
            yield record

    async def commit(self, offsets) -> None:
        self.commits.append(offsets)
        raise RuntimeError("rebalance")


async def test_commit_failure_does_not_stop_the_loop() -> None:
    consumer = InlineConsumer()
    handled: list[str] = []

    @consumer.on("CreateTicket")
    async def handler(_session, envelope) -> None:
        handled.append(envelope.message_id)

    records = [FakeRecord(value=event().to_bytes(), offset=i) for i in range(2)]
    consumer._consumer = FakeKafkaConsumer(records)
    await consumer._run()
    assert len(handled) == 2
    assert len(consumer._consumer.commits) == 2


async def test_readiness_fails_when_a_consumer_loop_died() -> None:
    import asyncio

    consumer = InlineConsumer()
    check = consumers_alive([consumer])
    with pytest.raises(RuntimeError, match="inline-dlq"):
        await check()  # hiç başlamadı

    async def forever() -> None:
        await asyncio.Event().wait()

    consumer._task = asyncio.create_task(forever())
    await check()
    consumer._task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await consumer._task
    with pytest.raises(RuntimeError):
        await check()
