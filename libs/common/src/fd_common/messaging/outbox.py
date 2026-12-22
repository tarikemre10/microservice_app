"""Transactional outbox: messages are written to a table in the same transaction as the data.

OutboxPublisher sends them to Kafka.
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

    # Sequential id: the publisher sends messages in this order.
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
    """Idempotent consumer: processed messages, per consumer group."""

    __tablename__ = "processed_messages"

    consumer: Mapped[str] = mapped_column(String(255), primary_key=True)
    message_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    processed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


def _enqueue(session: AsyncSession, topic: str, key: str | None, envelope: Envelope) -> Envelope:
    headers = envelope.header_dict()
    # The publisher sends in a separate loop where the request/message context is gone, so the
    # context (W3C traceparent) is stored in the row headers now and reaches the consumer as Kafka
    # headers. The short PRODUCER span marks "this message was sent".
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
    """Publishes a domain event. `key` is the aggregate id; events with the same key keep their
    order.
    """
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
    """Sends a command from the saga orchestrator; the reply goes to the `reply_to` topic."""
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
    """Sends the reply to a command. The type becomes `<Command>Reply` and saga_id is kept."""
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
