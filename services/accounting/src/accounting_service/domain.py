"""Accounting domain: simulated card authorization (pure Python).

There is no real payment provider. Order only passes the last 4 digits of the card; cards
ending in `0002` are declined (test card for the rejection scenario).
"""

from enum import StrEnum

DECLINED_CARD_SUFFIX = "0002"
CARD_DECLINED = "CARD_DECLINED"
AUTHORIZATION_REVERSED = "AUTHORIZATION_REVERSED"


class PaymentState(StrEnum):
    AUTHORIZED = "AUTHORIZED"
    DECLINED = "DECLINED"
    REVERSED = "REVERSED"  # Cancel Order Saga: authorization reversed


def authorize(card_last4: str) -> tuple[PaymentState, str | None]:
    """Returns the authorization result and the decline reason, if any."""
    if card_last4 == DECLINED_CARD_SUFFIX:
        return PaymentState.DECLINED, CARD_DECLINED
    return PaymentState.AUTHORIZED, None
