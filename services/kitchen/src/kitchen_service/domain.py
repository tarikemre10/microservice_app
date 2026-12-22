"""Kitchen domain: ticket state machine (pure Python, tested without a DB).

A ticket is the kitchen's view of an order; its id is the order id. Saga commands and the
restaurant API change state only through `apply`.
"""

from collections.abc import Mapping
from enum import StrEnum


class TicketState(StrEnum):
    CREATE_PENDING = "CREATE_PENDING"  # saga running, not visible to the restaurant yet
    AWAITING_ACCEPTANCE = "AWAITING_ACCEPTANCE"
    CREATE_REJECTED = "CREATE_REJECTED"
    ACCEPTED = "ACCEPTED"
    PREPARING = "PREPARING"
    READY_FOR_PICKUP = "READY_FOR_PICKUP"
    PICKED_UP = "PICKED_UP"
    CANCEL_PENDING = "CANCEL_PENDING"  # semantic lock: cannot be accepted while cancelling
    CANCELLED = "CANCELLED"
    DECLINED = "DECLINED"  # declined by the restaurant before accepting


class TicketAction(StrEnum):
    APPROVE = "approve"  # ApproveTicket (Create Order Saga, step 5)
    REJECT = "reject"  # RejectTicket (Create Order Saga compensation)
    ACCEPT = "accept"  # restaurant accepted
    DECLINE = "decline"  # restaurant declined
    START_PREPARING = "start_preparing"
    MARK_READY = "mark_ready"
    PICK_UP = "pick_up"  # DeliveryPickedUp
    BEGIN_CANCEL = "begin_cancel"  # BeginCancelTicket (Cancel Order Saga pivot)
    CONFIRM_CANCEL = "confirm_cancel"  # ConfirmCancelTicket


S, A = TicketState, TicketAction

# Ticket state machine from docs/messaging.md §6. Any transition not listed is invalid.
TRANSITIONS: Mapping[tuple[TicketState, TicketAction], TicketState] = {
    (S.CREATE_PENDING, A.APPROVE): S.AWAITING_ACCEPTANCE,
    (S.CREATE_PENDING, A.REJECT): S.CREATE_REJECTED,
    (S.AWAITING_ACCEPTANCE, A.ACCEPT): S.ACCEPTED,
    (S.AWAITING_ACCEPTANCE, A.DECLINE): S.DECLINED,
    (S.AWAITING_ACCEPTANCE, A.BEGIN_CANCEL): S.CANCEL_PENDING,
    (S.CANCEL_PENDING, A.CONFIRM_CANCEL): S.CANCELLED,
    (S.ACCEPTED, A.START_PREPARING): S.PREPARING,
    (S.PREPARING, A.MARK_READY): S.READY_FOR_PICKUP,
    (S.READY_FOR_PICKUP, A.PICK_UP): S.PICKED_UP,
}

# Each action has one target state; if the ticket is already there the action is a repeat.
TARGET: Mapping[TicketAction, TicketState] = {
    action: target for (_, action), target in TRANSITIONS.items()
}

# States accepted by the restaurant (can no longer be cancelled).
ACCEPTED_STATES = frozenset({S.ACCEPTED, S.PREPARING, S.READY_FOR_PICKUP, S.PICKED_UP})

# States listed on the restaurant screen by default.
ACTIVE_STATES = (S.AWAITING_ACCEPTANCE, S.ACCEPTED, S.PREPARING, S.READY_FOR_PICKUP)

# Tickets in a running saga (CREATE_PENDING) or rejected by the saga are never shown.
HIDDEN_STATES = frozenset({S.CREATE_PENDING, S.CREATE_REJECTED})


class DeclineReason(StrEnum):
    OUT_OF_STOCK = "OUT_OF_STOCK"
    TOO_BUSY = "TOO_BUSY"
    CLOSING = "CLOSING"
    OTHER = "OTHER"


class UnsupportedStateTransition(Exception):
    def __init__(self, state: TicketState, action: TicketAction) -> None:
        super().__init__(f"{state} durumundaki ticket'a '{action}' uygulanamaz.")
        self.state = state
        self.action = action


def apply(state: TicketState, action: TicketAction) -> tuple[TicketState, bool]:
    """Returns the new state and whether it changed.

    If the ticket is already in the target state (same command/request again) nothing changes:
    saga retries and double clicks do not fail and no second event is published.
    """
    if TARGET[action] == state:
        return state, False
    try:
        return TRANSITIONS[(state, action)], True
    except KeyError:
        raise UnsupportedStateTransition(state, action) from None
