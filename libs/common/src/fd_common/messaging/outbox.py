"""Transactional outbox: mesajlar iş verisiyle aynı transaction'da tabloya yazılır.

Kitap: Transactional outbox (s. 98). Kafka'ya gönderimi OutboxPublisher yapar.
"""

from datetime import datetime
from typing import Any

from opentelemetry.trace import SpanKind
from sqlalchemy import BigInteger, DateTime, Identity, Index, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from fd_common.context import get_service_name, request_id_var
from fd_common.db import Base
from fd_common.messaging.envelope import Envelope, MessageKind, Outcome
from fd_common.tracing import inject_context, tracer


class OutboxMessage(Base):
    __tablename__ = "outbox"

    # Sıralı id: publisher mesajları bu sırayla gönderir.
    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    message_id: Mapped[str] = mapped_column(String(64), unique=True)
    topic: Mapped[str] = mapped_column(String(255))
    key: Mapped[str | None] = mapped_column(String(255))
    type: Mapped[str] = mapped_column(String(255))
    kind: Mapped[str] = mapped_column(String(16))
    value: Mapped[dict[str, Any]] = mapped_column(JSONB)
    headers: Mapped[dict[str, str]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        Index("ix_outbox_unpublished", "id", postgresql_where=published_at.is_(None)),
    )


class ProcessedMessage(Base):
    """Idempotent consumer: işlenmiş mesajların kaydı (consumer grubu başına)."""

    __tablename__ = "processed_messages"

    consumer: Mapped[str] = mapped_column(String(255), primary_key=True)
    message_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    processed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


def _enqueue(session: AsyncSession, topic: str, key: str | None, envelope: Envelope) -> Envelope:
    headers = envelope.header_dict()
    # Gönderimi publisher ayrı bir döngüde yapar; o an istek/mesaj bağlamı kaybolmuş olur.
    # Bu yüzden bağlam (W3C traceparent) satırın header'larına şimdi yazılır ve Kafka
    # header'ı olarak consumer'a ulaşır. Kısa PRODUCER span'i "bu mesaj gönderildi"yi gösterir.
    with tracer.start_as_current_span(
        f"{envelope.type} send",
        kind=SpanKind.PRODUCER,
        attributes={
            "messaging.system": "kafka",
            "messaging.destination.name": topic,
            "messaging.message.id": envelope.message_id,
            "messaging.operation.type": "send",
            **({"saga.id": envelope.saga_id} if envelope.saga_id else {}),
        },
    ):
        inject_context(headers)
    session.add(
        OutboxMessage(
            message_id=envelope.message_id,
            topic=topic,
            key=key,
            type=envelope.type,
            kind=envelope.kind.value,
            value=envelope.model_dump(mode="json"),
            headers=headers,
        )
    )
    return envelope


def publish_event(
    session: AsyncSession, topic: str, type: str, payload: dict[str, Any], key: str
) -> Envelope:
    """Domain event yayınlar. `key` aggregate id'sidir; event'leri bu sırayla gider."""
    envelope = Envelope(
        type=type,
        kind=MessageKind.EVENT,
        source=get_service_name(),
        payload=payload,
        request_id=request_id_var.get(),
    )
    return _enqueue(session, topic, key, envelope)


def send_command(
    session: AsyncSession,
    topic: str,
    type: str,
    payload: dict[str, Any],
    saga_id: str,
    reply_to: str,
    key: str | None = None,
) -> Envelope:
    """Saga orkestratöründen bir katılımcıya komut gönderir; cevap `reply_to` topic'ine gelir."""
    envelope = Envelope(
        type=type,
        kind=MessageKind.COMMAND,
        source=get_service_name(),
        payload=payload,
        request_id=request_id_var.get(),
        saga_id=saga_id,
        reply_to=reply_to,
    )
    return _enqueue(session, topic, key or saga_id, envelope)


def reply(
    session: AsyncSession,
    command: Envelope,
    outcome: Outcome,
    payload: dict[str, Any] | None = None,
) -> Envelope:
    """Bir komutun cevabını gönderir. Tür adı `<Komut>Reply` olur, saga_id korunur."""
    if command.kind is not MessageKind.COMMAND or not command.reply_to:
        raise ValueError("Yalnızca reply_to içeren bir komuta cevap verilebilir.")
    envelope = Envelope(
        type=f"{command.type}Reply",
        kind=MessageKind.REPLY,
        source=get_service_name(),
        payload=payload or {},
        request_id=request_id_var.get(),
        saga_id=command.saga_id,
        outcome=outcome,
    )
    return _enqueue(session, command.reply_to, command.saga_id, envelope)
