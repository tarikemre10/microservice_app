"""Kafka consumer'ları (kitap: Idempotent message handling, s. 100).

İki katman vardır:
- `BaseMessageConsumer`: veritabanından bağımsız Kafka döngüsü. Mesajı açar, türüne göre
  handler'ı bulur, correlation id'yi (request_id) contextvar'a yükler. Kafka offset'i ancak
  mesaj işlendikten ya da dead letter topic'e yazıldıktan sonra elle commit edilir: en az bir
  kez teslim, mesaj hiçbir zaman sessizce kaybolmaz.
- `MessageConsumer`: Postgres'li servislerin consumer'ı. Her mesaj için `processed_messages`
  kaydı ve handler aynı DB transaction'ında çalışır: en az bir kez teslim + tekrarların
  atlanması = mesaj etkin olarak bir kez işlenir.

Hata yönetimi (Aşama 12):
- **Geçici hata** (`is_transient`: DB/ağ bağlantısı kopuk): artan beklemeyle süresiz yeniden
  denenir; partition bekler, bağımlılık geri gelince mesaj işlenir.
- **Kalıcı hata** (kod hatası, beklenmeyen veri) ve bozuk mesaj: `max_attempts` denemeden sonra
  `dead-letters` topic'ine orijinal baytlar + `dlq.*` header'larıyla yazılır, offset ilerler.

Başka bir depolama kullanan servis (ör. Order History / MongoDB) tabandan türeyip `_process`'i
kendi idempotency yöntemiyle yazar.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable, Mapping
from datetime import UTC, datetime
from typing import Any

from aiokafka import AIOKafkaConsumer, AIOKafkaProducer, ConsumerRecord, TopicPartition
from opentelemetry.trace import SpanKind, Status, StatusCode
from pydantic import ValidationError
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import DBAPIError, InterfaceError, OperationalError
from sqlalchemy.ext.asyncio import AsyncSession

from fd_common.context import request_id_var
from fd_common.db import Database
from fd_common.messaging.envelope import Envelope, headers_from_kafka, headers_to_kafka
from fd_common.messaging.outbox import ProcessedMessage
from fd_common.metrics import MESSAGE_RETRIES, MESSAGES_PROCESSED
from fd_common.tracing import extract_context, tracer

Handler = Callable[[AsyncSession, Envelope], Awaitable[None]]
AnyHandler = Callable[[Any, Envelope], Awaitable[Any]]
logger = logging.getLogger("fd.consumer")

DEAD_LETTER_TOPIC = "dead-letters"
_ERROR_HEADER_LIMIT = 500


class MalformedMessage(Exception):
    """Zarf olarak çözülemeyen mesaj: doğrudan dead letter topic'e gider."""


class BaseMessageConsumer:
    # create_app, True ise consumer'ı başlatmadan önce Postgres'i bağlar (attach_db).
    needs_database = False

    def __init__(
        self,
        group_id: str,
        topics: list[str],
        max_attempts: int = 3,
        retry_backoff: float = 0.5,
        max_backoff: float = 10.0,
    ) -> None:
        self.group_id = group_id
        self.topics = topics
        self.max_attempts = max_attempts
        self.retry_backoff = retry_backoff
        self.max_backoff = max_backoff
        self.handlers: dict[str, AnyHandler] = {}
        self._consumer: AIOKafkaConsumer | None = None
        self._producer: AIOKafkaProducer | None = None
        self._task: asyncio.Task[None] | None = None
        self._last_error: BaseException | None = None

    def on(self, message_type: str) -> Callable[[AnyHandler], AnyHandler]:
        """Bir mesaj türü için handler kaydeder: `@consumer.on("OrderCreated")`."""

        def register(handler: AnyHandler) -> AnyHandler:
            self.handlers[message_type] = handler
            return handler

        return register

    def attach_producer(self, producer: AIOKafkaProducer) -> None:
        """create_app bağlar: kalıcı hatalı mesajlar dead letter topic'e bununla yazılır."""
        self._producer = producer

    def is_transient(self, exc: BaseException) -> bool:
        """Bağımlılık geri gelince kendiliğinden düzelecek hata mı? Alt sınıflar genişletir."""
        return isinstance(exc, OSError | TimeoutError)

    @property
    def is_running(self) -> bool:
        return self._task is not None and not self._task.done()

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
            try:
                await self._consumer.commit({tp: record.offset + 1})
            except Exception:
                # Ör. uzun bir bekleme sırasında grup yeniden dengelendi. Mesaj tekrar gelir,
                # idempotent consumer onu atlar; döngü durmamalı.
                logger.warning(
                    "offset commit failed",
                    exc_info=True,
                    extra={"topic": record.topic, "offset": record.offset},
                )

    async def _process_record(self, record: ConsumerRecord) -> None:
        headers = headers_from_kafka(record.headers)
        try:
            envelope = Envelope.from_bytes(record.value)
        except ValidationError as exc:
            logger.error(
                "malformed message", extra={"topic": record.topic, "offset": record.offset}
            )
            await self._dead_letter(record.value, headers, MalformedMessage(str(exc)), record)
            MESSAGES_PROCESSED.labels(self.group_id, "malformed", "dead_lettered").inc()
            return
        await self.handle(envelope, headers, topic=record.topic, record=record)

    # ----------------------------------------------------------------------- işleme

    async def handle(
        self,
        envelope: Envelope,
        headers: Mapping[str, str] | None = None,
        topic: str | None = None,
        record: ConsumerRecord | None = None,
    ) -> bool:
        """Mesajı işler. Handler çalıştıysa True; atlandıysa (bilinmeyen tür, tekrar) ya da
        dead letter topic'e gittiyse False.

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
                if result == "failed":
                    error = self._last_error
                    if await self._dead_letter(
                        record.value if record else envelope.to_bytes(),
                        dict(headers or {}),
                        error,
                        record,
                        topic,
                    ):
                        result = "dead_lettered"
            MESSAGES_PROCESSED.labels(self.group_id, envelope.type, result).inc()
            return result == "ok"
        finally:
            request_id_var.reset(token)

    async def _handle_with_retries(
        self, envelope: Envelope, handler: AnyHandler, log_extra: dict[str, str], span: Any
    ) -> str:
        """Sonuç: "ok", "duplicate" ya da "failed" (kalıcı hata, denemeler tükendi).

        Geçici hatalar deneme hakkından düşmez: bağımlılık geri gelene kadar beklenir.
        """
        attempt = transient_streak = 0
        while True:
            try:
                if not await self._process(envelope, handler):
                    logger.info("duplicate message skipped", extra=log_extra)
                    span.set_attribute("messaging.duplicate", True)
                    return "duplicate"
                logger.info("message handled", extra=log_extra)
                return "ok"
            except Exception as exc:
                self._last_error = exc
                if self.is_transient(exc):
                    transient_streak += 1
                    delay = min(self.retry_backoff * 2 ** (transient_streak - 1), self.max_backoff)
                    MESSAGE_RETRIES.labels(self.group_id, "transient").inc()
                    logger.warning(
                        "transient failure, retrying",
                        extra={**log_extra, "error": repr(exc), "retry_in": delay},
                    )
                    await asyncio.sleep(delay)
                    continue
                attempt += 1
                transient_streak = 0
                logger.exception("message handler failed", extra={**log_extra, "attempt": attempt})
                span.record_exception(exc, attributes={"attempt": attempt})
                if attempt >= self.max_attempts:
                    span.set_status(Status(StatusCode.ERROR, "permanent failure"))
                    return "failed"
                MESSAGE_RETRIES.labels(self.group_id, "permanent").inc()
                await asyncio.sleep(self.retry_backoff * attempt)

    async def _dead_letter(
        self,
        value: bytes,
        headers: dict[str, str],
        error: BaseException | None,
        record: ConsumerRecord | None,
        topic: str | None = None,
    ) -> bool:
        """Mesajı dead letter topic'e yazar. Kafka'ya ulaşılamazsa yazılana kadar dener: offset
        ancak bundan sonra commit edilir ("ya işlendi ya DLQ'da"). Producer yoksa (testler)
        yalnızca loglar ve False döner."""
        dlq_headers = {
            **headers,
            "dlq.consumer": self.group_id,
            "dlq.topic": record.topic if record else (topic or ""),
            "dlq.partition": str(record.partition) if record else "",
            "dlq.offset": str(record.offset) if record else "",
            "dlq.error": f"{type(error).__name__}: {error}"[:_ERROR_HEADER_LIMIT],
            "dlq.failed_at": datetime.now(UTC).isoformat(),
        }
        if self._producer is None:
            logger.error("message dropped (no dead letter producer)", extra=dlq_headers)
            return False
        delay = self.retry_backoff
        while True:
            try:
                await self._producer.send_and_wait(
                    DEAD_LETTER_TOPIC,
                    value=value,
                    key=record.key if record else None,
                    headers=headers_to_kafka(dlq_headers),
                )
                logger.error("message moved to dead letter topic", extra=dlq_headers)
                return True
            except Exception:
                logger.warning("dead letter publish failed, retrying", exc_info=True)
                await asyncio.sleep(delay)
                delay = min(delay * 2, self.max_backoff)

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

    def is_transient(self, exc: BaseException) -> bool:
        # Bağlantı/sunucu hataları geçicidir; IntegrityError gibi veri hataları değildir.
        if isinstance(exc, OperationalError | InterfaceError):
            return True
        if isinstance(exc, DBAPIError) and exc.connection_invalidated:
            return True
        return super().is_transient(exc)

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
