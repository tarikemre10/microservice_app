"""Delivery domain'i: teslimat durum makinesi (saf Python, DB'siz test edilir).

Teslimat, restoran siparişi kabul edince (TicketAccepted) açılır; id'si siparişin id'sidir.
"""

from collections.abc import Mapping
from enum import StrEnum


class DeliveryState(StrEnum):
    WAITING_FOR_COURIER = "WAITING_FOR_COURIER"
    COURIER_ASSIGNED = "COURIER_ASSIGNED"
    PICKED_UP = "PICKED_UP"
    DELIVERED = "DELIVERED"


class DeliveryAction(StrEnum):
    ASSIGN = "assign"  # müsait kurye bulundu
    PICK_UP = "pick_up"  # kurye restorandan aldı (ticket hazırsa)
    DELIVER = "deliver"  # kurye müşteriye teslim etti


S, A = DeliveryState, DeliveryAction

# docs/messaging.md §6'daki Delivery durum makinesi.
TRANSITIONS: Mapping[tuple[DeliveryState, DeliveryAction], DeliveryState] = {
    (S.WAITING_FOR_COURIER, A.ASSIGN): S.COURIER_ASSIGNED,
    (S.COURIER_ASSIGNED, A.PICK_UP): S.PICKED_UP,
    (S.PICKED_UP, A.DELIVER): S.DELIVERED,
}
TARGET: Mapping[DeliveryAction, DeliveryState] = {a: t for (_, a), t in TRANSITIONS.items()}


class UnsupportedStateTransition(Exception):
    def __init__(self, state: DeliveryState, action: DeliveryAction) -> None:
        super().__init__(f"{state} durumundaki teslimata '{action}' uygulanamaz.")
        self.state = state
        self.action = action


class TicketNotReady(Exception):
    """Restoran siparişi henüz hazır işaretlemedi (TicketReadyForPickup gelmedi)."""


def apply(state: DeliveryState, action: DeliveryAction) -> tuple[DeliveryState, bool]:
    """Yeni durumu ve değişip değişmediğini döner; hedef durumdaysa tekrar sayılır (no-op)."""
    if TARGET[action] == state:
        return state, False
    try:
        return TRANSITIONS[(state, action)], True
    except KeyError:
        raise UnsupportedStateTransition(state, action) from None


def check_pickup(state: DeliveryState, ready_for_pickup: bool) -> None:
    """Teslim alma ön koşulu (docs/domain.md): ticket READY_FOR_PICKUP olmalı."""
    if state is S.COURIER_ASSIGNED and not ready_for_pickup:
        raise TicketNotReady("Sipariş henüz hazır değil.")
