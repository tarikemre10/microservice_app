"""Delivery domain: delivery state machine (pure Python, tested without a DB).

A delivery is opened when the restaurant accepts the order (TicketAccepted); its id is the
order id.
"""

from collections.abc import Mapping
from enum import StrEnum


class DeliveryState(StrEnum):
    WAITING_FOR_COURIER = "WAITING_FOR_COURIER"
    COURIER_ASSIGNED = "COURIER_ASSIGNED"
    PICKED_UP = "PICKED_UP"
    DELIVERED = "DELIVERED"


class DeliveryAction(StrEnum):
    ASSIGN = "assign"  # available courier found
    PICK_UP = "pick_up"  # courier picked it up at the restaurant (if the ticket is ready)
    DELIVER = "deliver"  # courier delivered it to the customer
    RELEASE = "release"  # courier gave it back before pickup


S, A = DeliveryState, DeliveryAction

# Delivery state machine from docs/messaging.md §6.
TRANSITIONS: Mapping[tuple[DeliveryState, DeliveryAction], DeliveryState] = {
    (S.WAITING_FOR_COURIER, A.ASSIGN): S.COURIER_ASSIGNED,
    (S.COURIER_ASSIGNED, A.PICK_UP): S.PICKED_UP,
    (S.COURIER_ASSIGNED, A.RELEASE): S.WAITING_FOR_COURIER,
    (S.PICKED_UP, A.DELIVER): S.DELIVERED,
}
TARGET: Mapping[DeliveryAction, DeliveryState] = {a: t for (_, a), t in TRANSITIONS.items()}


class UnsupportedStateTransition(Exception):
    def __init__(self, state: DeliveryState, action: DeliveryAction) -> None:
        super().__init__(f"{state} durumundaki teslimata '{action}' uygulanamaz.")
        self.state = state
        self.action = action


class TicketNotReady(Exception):
    """The restaurant has not marked the order ready yet (no TicketReadyForPickup)."""


def apply(state: DeliveryState, action: DeliveryAction) -> tuple[DeliveryState, bool]:
    """Returns the new state and whether it changed; being in the target state is a no-op."""
    if TARGET[action] == state:
        return state, False
    try:
        return TRANSITIONS[(state, action)], True
    except KeyError:
        raise UnsupportedStateTransition(state, action) from None


def check_pickup(state: DeliveryState, ready_for_pickup: bool) -> None:
    """Pickup precondition (docs/domain.md): the ticket must be READY_FOR_PICKUP."""
    if state is S.COURIER_ASSIGNED and not ready_for_pickup:
        raise TicketNotReady("Sipariş henüz hazır değil.")
