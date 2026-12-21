"""Accounting servisinin mesaj karşılayıcıları (accounting.commands).

- `AuthorizeCard`: Create Order Saga'nın pivot adımı. Sonuç kalıcı olarak kaydedilir;
  aynı sipariş için komut tekrar gelirse yeniden karar verilmez, kayıtlı sonuç döner.
- `ReverseAuthorization`: Cancel Order Saga'nın retriable adımı; hiç başarısız olmaz.
"""

import logging
from decimal import Decimal

from fd_common.messaging import Envelope, MessageConsumer, Outcome, reply
from sqlalchemy.ext.asyncio import AsyncSession

from accounting_service.domain import AUTHORIZATION_REVERSED, PaymentState, authorize
from accounting_service.models import Payment

COMMANDS_TOPIC = "accounting.commands"

logger = logging.getLogger("accounting")
consumer = MessageConsumer("accounting", [COMMANDS_TOPIC])


@consumer.on("AuthorizeCard")
async def on_authorize_card(session: AsyncSession, command: Envelope) -> None:
    payload = command.payload
    order_id = payload["orderId"]
    payment = await session.get(Payment, order_id)
    if payment is None:
        state, reason = authorize(payload["cardLast4"])
        payment = Payment(
            order_id=order_id,
            consumer_id=payload["consumerId"],
            amount=Decimal(payload["amount"]),
            card_last4=payload["cardLast4"],
            state=state,
            decline_reason=reason,
        )
        session.add(payment)
        logger.info("card authorization", extra={"order_id": order_id, "state": state})
    if payment.state == PaymentState.AUTHORIZED:
        reply(session, command, Outcome.SUCCESS)
    else:
        reason = payment.decline_reason or AUTHORIZATION_REVERSED
        reply(session, command, Outcome.FAILURE, {"reason": reason})


@consumer.on("ReverseAuthorization")
async def on_reverse_authorization(session: AsyncSession, command: Envelope) -> None:
    order_id = command.payload["orderId"]
    payment = await session.get(Payment, order_id, with_for_update=True)
    if payment is not None and payment.state == PaymentState.AUTHORIZED:
        payment.state = PaymentState.REVERSED
        logger.info("authorization reversed", extra={"order_id": order_id})
    # Kayıt yoksa ya da zaten geri alınmışsa da SUCCESS: geri alınacak bir yetki kalmadı.
    reply(session, command, Outcome.SUCCESS)
