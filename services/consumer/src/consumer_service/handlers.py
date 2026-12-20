"""Consumer servisinin mesaj karşılayıcıları.

- `UserRegistered` (auth.events): müşteri rolündeki kullanıcı için profil oluşturur.
- `VerifyConsumer` (consumer.commands): Create Order Saga'nın 2. adımı; müşteri sipariş
  verebilir mi? Salt okuma adımıdır, compensation'ı yoktur.
"""

import logging

from fd_common.messaging import Envelope, MessageConsumer, Outcome, reply
from fd_common.security import Role
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from consumer_service.models import Consumer

AUTH_EVENTS_TOPIC = "auth.events"
COMMANDS_TOPIC = "consumer.commands"

# FAILURE nedenleri (saga bunları sipariş red nedeni olarak kullanır).
CONSUMER_NOT_FOUND = "CONSUMER_NOT_FOUND"
CONSUMER_SUSPENDED = "CONSUMER_SUSPENDED"

logger = logging.getLogger("consumer")
consumer = MessageConsumer("consumer", [AUTH_EVENTS_TOPIC, COMMANDS_TOPIC])


@consumer.on("UserRegistered")
async def on_user_registered(session: AsyncSession, event: Envelope) -> None:
    payload = event.payload
    if payload.get("role") != Role.CUSTOMER:
        return  # restoran ve kurye kullanıcılarının müşteri profili olmaz
    await session.execute(
        insert(Consumer)
        .values(id=payload["userId"], name=payload["name"], email=payload["email"])
        .on_conflict_do_nothing(index_elements=[Consumer.id])
    )
    logger.info("consumer profile created", extra={"consumer_id": payload["userId"]})


@consumer.on("VerifyConsumer")
async def on_verify_consumer(session: AsyncSession, command: Envelope) -> None:
    consumer_id = command.payload.get("consumerId")
    profile = await session.get(Consumer, consumer_id) if consumer_id else None
    if profile is None:
        reason = CONSUMER_NOT_FOUND
    elif not profile.active:
        reason = CONSUMER_SUSPENDED
    else:
        reply(session, command, Outcome.SUCCESS)
        return
    logger.info(
        "consumer verification failed", extra={"consumer_id": consumer_id, "reason": reason}
    )
    reply(session, command, Outcome.FAILURE, {"reason": reason})
