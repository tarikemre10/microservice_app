"""Orkestrasyon tabanlı saga çerçevesi (kitap: Böl. 4.2, Eventuate Tram saga DSL'ine benzer).

Bir saga, adımlardan oluşan bir listedir (`SagaDefinition`). Her adımda en fazla:
- ileri yönde ya bir **komut** (`invoke`, cevabı beklenir) ya da bir **yerel işlem** (`local`),
- geri sarmada ya bir **compensation komutu** (`compensate`) ya da yerel işlem
  (`compensate_local`) bulunur.

`SagaManager` saga'nın durumunu `saga_instances` tablosunda kalıcı tutar:
- `start()`: yerel adımları hemen çalıştırır, ilk komutta durup cevabını bekler.
- `handle_reply()`: beklenen cevap gelince ileri gider; FAILURE gelirse tamamlanmış adımları
  ters sırayla geri sarar. Pivot'tan sonraki (retriable) bir adım ya da bir compensation
  başarısız olursa saga FAILED olur (elle müdahale; zaman aşımı/yeniden deneme Aşama 12).

Sipariş durumu, saga durumu ve gönderilen komut (outbox) aynı DB transaction'ında yazılır.
"""

import logging
import uuid
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from fd_common.messaging import Envelope, Outcome, send_command
from sqlalchemy.ext.asyncio import AsyncSession

from order_service.models import Order, SagaInstance

REPLY_TOPIC = "order.saga-replies"
UNKNOWN_REASON = "UNKNOWN"

logger = logging.getLogger("order.saga")


class SagaState(StrEnum):
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"  # tüm adımlar ileri yönde tamamlandı
    COMPENSATED = "COMPENSATED"  # bir adım başarısız oldu, geri sarma tamamlandı
    FAILED = "FAILED"  # retriable adım ya da compensation başarısız: elle müdahale gerekir


@dataclass
class SagaContext:
    session: AsyncSession
    saga: SagaInstance
    order: Order
    reply: Envelope | None = None

    @property
    def failure_reason(self) -> str:
        return self.saga.failure_reason or UNKNOWN_REASON


Payload = Callable[[SagaContext], dict[str, Any]]
LocalAction = Callable[[SagaContext], Awaitable[None] | None]


@dataclass(frozen=True)
class Command:
    topic: str
    type: str
    payload: Payload

    @property
    def reply_type(self) -> str:
        return f"{self.type}Reply"


@dataclass(frozen=True)
class Step:
    name: str
    invoke: Command | None = None
    local: LocalAction | None = None
    compensate: Command | None = None
    compensate_local: LocalAction | None = None
    # Pivot'tan sonraki adımlar: başarısız olmamaları gerekir, geri sarılmazlar.
    retriable: bool = False

    def __post_init__(self) -> None:
        if self.invoke and self.local:
            raise ValueError(f"{self.name}: bir adımda hem komut hem yerel işlem olamaz")
        if self.compensate and self.compensate_local:
            raise ValueError(f"{self.name}: compensation ya komut ya yerel işlem olmalı")


@dataclass(frozen=True)
class SagaDefinition:
    name: str
    steps: tuple[Step, ...]

    def commands(self) -> list[Command]:
        return [c for s in self.steps for c in (s.invoke, s.compensate) if c is not None]


async def _run(action: LocalAction, ctx: SagaContext) -> None:
    result = action(ctx)
    if result is not None:
        await result


class SagaManager:
    def __init__(self, definitions: Iterable[SagaDefinition]) -> None:
        self.definitions = {d.name: d for d in definitions}

    @property
    def reply_types(self) -> set[str]:
        return {c.reply_type for d in self.definitions.values() for c in d.commands()}

    # ----------------------------------------------------------------------- başlatma

    async def start(self, session: AsyncSession, name: str, order: Order) -> SagaInstance:
        """Saga'yı başlatır. Yerel adımdaki iş kuralı hatası (ör. geçersiz durum) yukarı çıkar."""
        saga = SagaInstance(
            id=uuid.uuid4().hex,
            saga_type=name,
            order_id=order.id,
            step=0,
            compensating=False,
            state=SagaState.RUNNING,
        )
        session.add(saga)
        ctx = SagaContext(session, saga, order)
        await self._forward(ctx, self.definitions[name], 0)
        logger.info("saga started", extra={"saga_id": saga.id, "saga": name, "order_id": order.id})
        return saga

    # ----------------------------------------------------------------------- cevaplar

    async def handle_reply(self, session: AsyncSession, reply: Envelope) -> None:
        log = {"saga_id": reply.saga_id, "reply": reply.type, "outcome": reply.outcome}
        # Satır kilidi: aynı saga'nın cevapları sırayla işlenir.
        saga = (
            await session.get(SagaInstance, reply.saga_id, with_for_update=True)
            if reply.saga_id
            else None
        )
        if saga is None or saga.state != SagaState.RUNNING or saga.expected_reply != reply.type:
            # Bilinmeyen saga, bitmiş saga ya da beklenmeyen (geç/tekrar) cevap: yok sayılır.
            logger.warning("unexpected saga reply ignored", extra=log)
            return
        order = await session.get(Order, saga.order_id, with_for_update=True)
        assert order is not None, "saga'nın siparişi yok"
        definition = self.definitions[saga.saga_type]
        ctx = SagaContext(session, saga, order, reply)
        step = definition.steps[saga.step]
        success = reply.outcome is Outcome.SUCCESS

        if saga.compensating:
            if success:
                await self._compensate(ctx, definition, saga.step - 1)
            else:
                self._fail(ctx, f"compensation {step.name} başarısız")
        elif success:
            await self._forward(ctx, definition, saga.step + 1)
        else:
            saga.failure_reason = str(reply.payload.get("reason") or UNKNOWN_REASON)
            if step.retriable:
                self._fail(ctx, f"retriable adım {step.name} başarısız")
            else:
                logger.info(
                    "saga step failed, compensating",
                    extra={**log, "step": step.name, "reason": saga.failure_reason},
                )
                saga.compensating = True
                await self._compensate(ctx, definition, saga.step - 1)

    # ----------------------------------------------------------------------- yürütme

    async def _forward(self, ctx: SagaContext, definition: SagaDefinition, start: int) -> None:
        for index in range(start, len(definition.steps)):
            step = definition.steps[index]
            ctx.saga.step = index
            if step.invoke is not None:
                self._send(ctx, step.invoke)
                return
            if step.local is not None:
                await _run(step.local, ctx)
        self._finish(ctx, SagaState.COMPLETED)

    async def _compensate(self, ctx: SagaContext, definition: SagaDefinition, start: int) -> None:
        for index in range(start, -1, -1):
            step = definition.steps[index]
            ctx.saga.step = index
            if step.compensate is not None:
                self._send(ctx, step.compensate)
                return
            if step.compensate_local is not None:
                await _run(step.compensate_local, ctx)
        self._finish(ctx, SagaState.COMPENSATED)

    def _send(self, ctx: SagaContext, command: Command) -> None:
        send_command(
            ctx.session,
            command.topic,
            command.type,
            command.payload(ctx),
            saga_id=ctx.saga.id,
            reply_to=REPLY_TOPIC,
        )
        ctx.saga.expected_reply = command.reply_type

    def _finish(self, ctx: SagaContext, state: SagaState) -> None:
        ctx.saga.state = state
        ctx.saga.expected_reply = None
        logger.info(
            "saga finished",
            extra={"saga_id": ctx.saga.id, "state": state, "order_id": ctx.order.id},
        )

    def _fail(self, ctx: SagaContext, message: str) -> None:
        ctx.saga.state = SagaState.FAILED
        ctx.saga.expected_reply = None
        logger.error(
            "saga failed, manual intervention needed",
            extra={"saga_id": ctx.saga.id, "order_id": ctx.order.id, "detail": message},
        )
