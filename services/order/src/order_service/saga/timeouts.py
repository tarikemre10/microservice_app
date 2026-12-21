"""Saga zaman aşımı bekçisi (Aşama 12).

Birkaç saniyede bir `deadline_at`'i geçmiş RUNNING sagaları bulur ve `handle_timeout`'u
çağırır. `FOR UPDATE SKIP LOCKED`: Order'ın birden fazla kopyası çalışırken her saga'yı tek
kopya işler; o an cevabı işlenen (`handle_reply` kilitlediği) saga atlanır.
"""

import asyncio
import logging

from fd_common.db import Database
from fd_common.tracing import tracer
from prometheus_client import Counter
from sqlalchemy import func, select

from order_service.models import SagaInstance
from order_service.saga.framework import SagaManager, SagaState

logger = logging.getLogger("order.saga.timeouts")

SAGA_TIMEOUTS = Counter(
    "saga_timeouts_total",
    "Zaman aşımına uğrayan saga adımları (action: compensate / retry)",
    ["saga", "step", "action"],
)


class SagaTimeoutWatcher:
    def __init__(
        self, db: Database, manager: SagaManager, interval: float = 5.0, batch_size: int = 20
    ) -> None:
        self.db = db
        self.manager = manager
        self.interval = interval
        self.batch_size = batch_size
        self._task: asyncio.Task[None] | None = None

    async def start(self) -> None:
        self._task = asyncio.create_task(self._run(), name="saga-timeout-watcher")

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def _run(self) -> None:
        while True:
            try:
                await self.check_once()
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("saga timeout check failed")
            await asyncio.sleep(self.interval)

    async def check_once(self) -> int:
        """Süresi geçmiş sagaları işler; işlenen saga sayısını döner."""
        async with self.db.session_factory() as session, session.begin():
            sagas = (
                await session.scalars(
                    select(SagaInstance)
                    .where(
                        SagaInstance.state == SagaState.RUNNING,
                        SagaInstance.deadline_at < func.now(),
                    )
                    .order_by(SagaInstance.deadline_at)
                    .limit(self.batch_size)
                    .with_for_update(skip_locked=True)
                )
            ).all()
            for saga in sagas:
                definition = self.manager.definitions[saga.saga_type]
                step = definition.steps[saga.step].name
                # Kendi trace'i: gönderilen compensation/yeniden deneme komutları bunun altında.
                with tracer.start_as_current_span(
                    f"{saga.saga_type} timeout",
                    attributes={"saga.id": saga.id, "saga.step": step, "order.id": saga.order_id},
                ):
                    action = await self.manager.handle_timeout(session, saga)
                SAGA_TIMEOUTS.labels(saga.saga_type, step, action).inc()
            return len(sagas)
