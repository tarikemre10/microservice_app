"""Consumer message handlers.

- `UserRegistered` (auth.events): creates a profile for customer users.
- `VerifyConsumer` (consumer.commands): step 2 of the Create Order Saga; can this customer
  order? Read-only step without compensation.
"""

import logging

from fd_common.messaging import Envelope, MessageConsumer, Outcome, reply
from fd_common.security import Role
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from consumer_service.models import Consumer

AUTH_EVENTS_TOPIC = "auth.events"
COMMANDS_TOPIC = "consumer.commands"

# FAILURE reasons (the saga uses them as the order rejection reason).
CONSUMER_NOT_FOUND = "CONSUMER_NOT_FOUND"
CONSUMER_SUSPENDED = "CONSUMER_SUSPENDED"

logger = logging.getLogger("consumer")
consumer = MessageConsumer("consumer", [AUTH_EVENTS_TOPIC, COMMANDS_TOPIC])


@consumer.on("UserRegistered")
async def on_user_registered(session: AsyncSession, event: Envelope) -> None:
    payload = event.payload
    if payload.get("role") != Role.CUSTOMER:
        return  # restaurant and courier users have no customer profile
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
