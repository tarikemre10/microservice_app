"""Idempotent Kafka consumer (kitap: Idempotent message handling, s. 100).

Her mesaj için `processed_messages`'a kayıt ve handler aynı DB transaction'ında çalışır.
Kafka offset'i ancak DB commit'inden sonra elle commit edilir:
en az bir kez teslim + tekrarların atlanması = mesaj etkin olarak bir kez işlenir.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable

from aiokafka import AIOKafkaConsumer, ConsumerRecord, TopicPartition
from pydantic import ValidationError
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from fd_common.context import request_id_var
from fd_common.db import Database
from fd_common.messaging.envelope import Envelope
from fd_common.messaging.outbox import ProcessedMessage

Handler = Callable[[AsyncSession, Envelope], Awaitable[None]]
logger = logging.getLogger("fd.consumer")


class MessageConsumer:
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
        self.handlers: dict[str, Handler] = {}
        self._db: Database | None = None
        self._consumer: AIOKafkaConsumer | None = None
        self._task: asyncio.Task[None] | None = None

    def on(self, message_type: str) -> Callable[[Handler], Handler]:
        """Bir mesaj türü için handler kaydeder: `@consumer.on("OrderCreated")`."""

        def register(handler: Handler) -> Handler:
            self.handlers[message_type] = handler
            return handler

        return register

    async def start(self, db: Database, bootstrap_servers: str) -> None:
        self._db = db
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
        await self.handle(envelope)

    async def handle(self, envelope: Envelope) -> bool:
        """Mesajı işler. Handler çalıştıysa True, atlandıysa (bilinmeyen tür/tekrar/hata) False."""
        handler = self.handlers.get(envelope.type)
        if handler is None:
            return False
        assert self._db is not None, "consumer start() edilmeden handle() çağrıldı"
        token = request_id_var.set(envelope.request_id)
        log_extra = {"message_type": envelope.type, "message_id": envelope.message_id}
        try:
            for attempt in range(1, self.max_attempts + 1):
                try:
                    async with self._db.session_factory() as session, session.begin():
                        if not await self._mark_processed(session, envelope.message_id):
                            logger.info("duplicate message skipped", extra=log_extra)
                            return False
                        await handler(session, envelope)
                    logger.info("message handled", extra=log_extra)
                    return True
                except Exception:
                    logger.exception(
                        "message handler failed", extra={**log_extra, "attempt": attempt}
                    )
                    if attempt < self.max_attempts:
                        await asyncio.sleep(self.retry_backoff * attempt)
            # Aşama 12: burada dead letter topic'e gönderilecek.
            logger.error("message dropped after retries", extra=log_extra)
            return False
        finally:
            request_id_var.reset(token)

    async def _mark_processed(self, session: AsyncSession, message_id: str) -> bool:
        result = await session.execute(
            insert(ProcessedMessage)
            .values(consumer=self.group_id, message_id=message_id)
            .on_conflict_do_nothing()
            .returning(ProcessedMessage.message_id)
        )
        return result.first() is not None

    def attach_db(self, db: Database) -> None:
        """Testlerde Kafka'sız `handle()` çağırabilmek için."""
        self._db = db
