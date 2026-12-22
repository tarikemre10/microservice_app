"""Polling publisher: moves unpublished outbox messages to Kafka in order.

Several replicas may run. Only the one holding the Postgres advisory lock publishes; if it
dies its connection closes, the lock is released and another replica takes over. This keeps
the send order of each aggregate's messages.
"""

import asyncio
import json
import logging
import zlib
from datetime import UTC, datetime, timedelta

from aiokafka import AIOKafkaProducer
from sqlalchemy import delete, select, text, update
from sqlalchemy.ext.asyncio import AsyncConnection

from fd_common.db import Database
from fd_common.messaging.envelope import headers_to_kafka
from fd_common.messaging.outbox import OutboxMessage
from fd_common.metrics import OUTBOX_PUBLISHED

logger = logging.getLogger("fd.outbox")


def lock_key(name: str) -> int:
    return zlib.crc32(f"outbox-publisher:{name}".encode())


class OutboxPublisher:
    def __init__(
        self,
        db: Database,
        producer: AIOKafkaProducer,
        name: str,
        interval: float = 0.5,
        batch_size: int = 100,
        retention: timedelta = timedelta(days=1),
        cleanup_every: float = 300.0,
    ) -> None:
        self.db = db
        self.producer = producer
        self.lock_key = lock_key(name)
        self.interval = interval
        self.batch_size = batch_size
        self.retention = retention
        self.cleanup_every = cleanup_every
        self._lock_conn: AsyncConnection | None = None
        self._task: asyncio.Task[None] | None = None
        self._last_cleanup = 0.0

    @property
    def is_leader(self) -> bool:
        return self._lock_conn is not None

    async def start(self) -> None:
        self._task = asyncio.create_task(self._run(), name="outbox-publisher")

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        await self._release_lock()

    async def _run(self) -> None:
        while True:
            try:
                if await self._ensure_lock():
                    sent = await self.publish_pending()
                    await self._maybe_cleanup()
                    if sent == self.batch_size:
                        continue  # backlog left, continue without waiting
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("outbox publish failed")
                await self._release_lock()
            await asyncio.sleep(self.interval)

    async def _ensure_lock(self) -> bool:
        """Tries to take the lock if we are not the leader; if we are, checks the connection is
        alive.
        """
        if self._lock_conn is not None:
            await self._lock_conn.execute(text("SELECT 1"))
            return True
        conn = await self.db.engine.connect()
        conn = await conn.execution_options(isolation_level="AUTOCOMMIT")
        acquired = (
            await conn.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": self.lock_key})
        ).scalar_one()
        if acquired:
            self._lock_conn = conn
            logger.info("outbox publisher became leader")
            return True
        await conn.close()
        return False

    async def _release_lock(self) -> None:
        if self._lock_conn is None:
            return
        try:
            await self._lock_conn.execute(
                text("SELECT pg_advisory_unlock(:k)"), {"k": self.lock_key}
            )
            await self._lock_conn.close()
        except Exception:  # noqa: BLE001 - connection may be gone; the lock drops anyway
            logger.warning("could not release outbox lock cleanly")
        self._lock_conn = None

    async def publish_pending(self) -> int:
        """Publishes one batch and returns the number of messages sent."""
        async with self.db.session_factory() as session:
            rows = (
                await session.scalars(
                    select(OutboxMessage)
                    .where(OutboxMessage.published_at.is_(None))
                    .order_by(OutboxMessage.id)
                    .limit(self.batch_size)
                )
            ).all()
            sent_ids: list[int] = []
            try:
                for row in rows:
                    await self.producer.send_and_wait(
                        row.topic,
                        value=_json_bytes(row.value),
                        key=row.key.encode() if row.key else None,
                        headers=headers_to_kafka(row.headers),
                    )
                    sent_ids.append(row.id)
                    OUTBOX_PUBLISHED.labels(row.topic).inc()
            finally:
                # Mark what was sent even on error; the rest is retried next round.
                if sent_ids:
                    await session.execute(
                        update(OutboxMessage)
                        .where(OutboxMessage.id.in_(sent_ids))
                        .values(published_at=datetime.now(UTC))
                    )
                    await session.commit()
            if sent_ids:
                logger.debug("published outbox messages", extra={"count": len(sent_ids)})
            return len(sent_ids)

    async def _maybe_cleanup(self) -> None:
        now = asyncio.get_running_loop().time()
        if now - self._last_cleanup < self.cleanup_every:
            return
        self._last_cleanup = now
        async with self.db.session_factory() as session:
            await session.execute(
                delete(OutboxMessage).where(
                    OutboxMessage.published_at < datetime.now(UTC) - self.retention
                )
            )
            await session.commit()


def _json_bytes(value: dict) -> bytes:
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False).encode()
