"""Kafka consumer'ları (kitap: Idempotent message handling, s. 100).

İki katman vardır:
- `BaseMessageConsumer`: veritabanından bağımsız Kafka döngüsü. Mesajı açar, türüne göre
  handler'ı bulur, hata olursa artan beklemeyle yeniden dener, correlation id'yi (request_id)
  contextvar'a yükler. Kafka offset'i ancak mesaj işlendikten (ya da atlandıktan) sonra elle
  commit edilir: en az bir kez teslim.
- `MessageConsumer`: Postgres'li servislerin consumer'ı. Her mesaj için `processed_messages`
  kaydı ve handler aynı DB transaction'ında çalışır: en az bir kez teslim + tekrarların
  atlanması = mesaj etkin olarak bir kez işlenir.

Başka bir depolama kullanan servis (ör. Order History / MongoDB) tabandan türeyip `_process`'i
kendi idempotency yöntemiyle yazar.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable, Mapping
from typing import Any

from aiokafka import AIOKafkaConsumer, ConsumerRecord, TopicPartition
from opentelemetry.trace import SpanKind, Status, StatusCode
from pydantic import ValidationError
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from fd_common.context import request_id_var
from fd_common.db import Database
from fd_common.messaging.envelope import Envelope, headers_from_kafka
from fd_common.messaging.outbox import ProcessedMessage
from fd_common.metrics import MESSAGES_PROCESSED
from fd_common.tracing import extract_context, tracer

Handler = Callable[[AsyncSession, Envelope], Awaitable[None]]
AnyHandler = Callable[[Any, Envelope], Awaitable[Any]]
logger = logging.getLogger("fd.consumer")


class BaseMessageConsumer:
    # create_app, True ise consumer'ı başlatmadan önce Postgres'i bağlar (attach_db).
    needs_database = False

    def __init__(
        self,
        group_id: str,
        topics: list[str],
        max_attempts: int = 3,
        retry_backoff: float = 0.5,
    ) -> None:
        self.group_id = group_id
        self.topics = topics
        self.max_attempts = max_attempts
        self.retry_backoff = retry_backoff
        self.handlers: dict[str, AnyHandler] = {}
        self._consumer: AIOKafkaConsumer | None = None
        self._task: asyncio.Task[None] | None = None

    def on(self, message_type: str) -> Callable[[AnyHandler], AnyHandler]:
        """Bir mesaj türü için handler kaydeder: `@consumer.on("OrderCreated")`."""

        def register(handler: AnyHandler) -> AnyHandler:
            self.handlers[message_type] = handler
            return handler

        return register

    # ----------------------------------------------------------------------- Kafka döngüsü

    async def start_consuming(self, bootstrap_servers: str) -> None:
        self._consumer = AIOKafkaConsumer(
            *self.topics,
            bootstrap_servers=bootstrap_servers,
            group_id=self.group_id,
            enable_auto_commit=False,
            auto_offset_reset="earliest",
        )
        await self._consumer.start()
        self._task = asyncio.create_task(self._run(), name=f"consumer-{self.group_id}")

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        if self._consumer:
            await self._consumer.stop()

    async def _run(self) -> None:
        assert self._consumer is not None
        async for record in self._consumer:
            await self._process_record(record)
            tp = TopicPartition(record.topic, record.partition)
            await self._consumer.commit({tp: record.offset + 1})

    async def _process_record(self, record: ConsumerRecord) -> None:
        try:
            envelope = Envelope.from_bytes(record.value)
        except ValidationError:
            logger.error(
                "malformed message skipped",
                extra={"topic": record.topic, "offset": record.offset},
            )
            return
        await self.handle(envelope, headers_from_kafka(record.headers), topic=record.topic)

    # ----------------------------------------------------------------------- işleme

    async def handle(
        self,
        envelope: Envelope,
        headers: Mapping[str, str] | None = None,
        topic: str | None = None,
    ) -> bool:
        """Mesajı işler. Handler çalıştıysa True, atlandıysa (bilinmeyen tür/tekrar/hata) False.

        `headers` Kafka header'larıdır: içindeki `traceparent`, CONSUMER span'inin ebeveyni
        olur; handler'ın DB çağrıları ve gönderdiği mesajlar bu span'in altına girer.
        """
        handler = self.handlers.get(envelope.type)
        if handler is None:
            return False
        token = request_id_var.set(envelope.request_id)
        log_extra = {"message_type": envelope.type, "message_id": envelope.message_id}
        attributes = {
            "messaging.system": "kafka",
            "messaging.consumer.group.name": self.group_id,
            "messaging.message.id": envelope.message_id,
            "messaging.operation.type": "process",
            **({"messaging.destination.name": topic} if topic else {}),
            **({"saga.id": envelope.saga_id} if envelope.saga_id else {}),
        }
        try:
            with tracer.start_as_current_span(
                f"{envelope.type} process",
                context=extract_context(headers or {}),
                kind=SpanKind.CONSUMER,
                attributes=attributes,
                record_exception=False,
                set_status_on_exception=False,
            ) as span:
                result = await self._handle_with_retries(envelope, handler, log_extra, span)
            MESSAGES_PROCESSED.labels(self.group_id, envelope.type, result).inc()
            return result == "ok"
        finally:
            request_id_var.reset(token)

    async def _handle_with_retries(
        self, envelope: Envelope, handler: AnyHandler, log_extra: dict[str, str], span: Any
    ) -> str:
        """Sonuç: "ok", "duplicate" ya da "failed"."""
        for attempt in range(1, self.max_attempts + 1):
            try:
                if not await self._process(envelope, handler):
                    logger.info("duplicate message skipped", extra=log_extra)
                    span.set_attribute("messaging.duplicate", True)
                    return "duplicate"
                logger.info("message handled", extra=log_extra)
                return "ok"
            except Exception as exc:
                logger.exception("message handler failed", extra={**log_extra, "attempt": attempt})
                span.record_exception(exc, attributes={"attempt": attempt})
                if attempt < self.max_attempts:
                    await asyncio.sleep(self.retry_backoff * attempt)
        # Aşama 12: burada dead letter topic'e gönderilecek.
        logger.error("message dropped after retries", extra=log_extra)
        span.set_status(Status(StatusCode.ERROR, "dropped after retries"))
        return "failed"

    async def _process(self, envelope: Envelope, handler: AnyHandler) -> bool:
        """Handler'ı idempotent biçimde çalıştırır; mesaj daha önce işlendiyse False döner."""
        raise NotImplementedError


class MessageConsumer(BaseMessageConsumer):
    """Postgres'li servisler: `processed_messages` kaydı ve handler aynı transaction'da."""

    needs_database = True

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._db: Database | None = None

    def attach_db(self, db: Database) -> None:
        """create_app bağlar; testlerde Kafka'sız `handle()` çağırmak için de kullanılır."""
        self._db = db

    async def start(self, db: Database, bootstrap_servers: str) -> None:
        self.attach_db(db)
        await self.start_consuming(bootstrap_servers)

    async def _process(self, envelope: Envelope, handler: AnyHandler) -> bool:
        assert self._db is not None, "consumer'a veritabanı bağlanmadan handle() çağrıldı"
        async with self._db.session_factory() as session, session.begin():
            if not await self._mark_processed(session, envelope.message_id):
                return False
            await handler(session, envelope)
        return True

    async def _mark_processed(self, session: AsyncSession, message_id: str) -> bool:
        result = await session.execute(
            insert(ProcessedMessage)
            .values(consumer=self.group_id, message_id=message_id)
            .on_conflict_do_nothing()
            .returning(ProcessedMessage.message_id)
        )
        return result.first() is not None
