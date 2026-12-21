"""Accounting domain'i: ödeme yetkilendirme simülasyonu (saf Python).

Gerçek bir ödeme sağlayıcısı yoktur. Order servisi kartın yalnızca son 4 hanesini taşır (K77);
test red kartı olarak sonu `0002` ile biten kartlar reddedilir (S2 senaryosu).
"""

from enum import StrEnum

DECLINED_CARD_SUFFIX = "0002"
CARD_DECLINED = "CARD_DECLINED"
AUTHORIZATION_REVERSED = "AUTHORIZATION_REVERSED"


class PaymentState(StrEnum):
    AUTHORIZED = "AUTHORIZED"
    DECLINED = "DECLINED"
    REVERSED = "REVERSED"  # Cancel Order Saga: yetki geri alındı


def authorize(card_last4: str) -> tuple[PaymentState, str | None]:
    """Yetkilendirme sonucunu ve (reddedildiyse) nedenini döner."""
    if card_last4 == DECLINED_CARD_SUFFIX:
        return PaymentState.DECLINED, CARD_DECLINED
    return PaymentState.AUTHORIZED, None
