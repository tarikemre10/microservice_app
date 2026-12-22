"""Ticket state machine (unit tests without a DB)."""

from itertools import product

import pytest
from kitchen_service.domain import (
    TARGET,
    TRANSITIONS,
    TicketAction,
    TicketState,
    UnsupportedStateTransition,
    apply,
)
from kitchen_service.models import Ticket

S, A = TicketState, TicketAction


@pytest.mark.parametrize(("transition", "expected"), TRANSITIONS.items())
def test_documented_transitions(transition, expected) -> None:
    state, action = transition
    assert apply(state, action) == (expected, True)


def test_repeating_an_action_is_a_no_op() -> None:
    for action, target in TARGET.items():
        assert apply(target, action) == (target, False)


def test_every_other_transition_is_rejected() -> None:
    invalid = [(s, a) for s, a in product(S, A) if (s, a) not in TRANSITIONS and TARGET[a] != s]
    assert invalid  # many combinations are outside the table
    for state, action in invalid:
        with pytest.raises(UnsupportedStateTransition):
            apply(state, action)


@pytest.mark.parametrize("state", [S.ACCEPTED, S.PREPARING, S.READY_FOR_PICKUP, S.PICKED_UP])
def test_accepted_ticket_cannot_be_cancelled(state) -> None:
    with pytest.raises(UnsupportedStateTransition):
        apply(state, A.BEGIN_CANCEL)


def test_cancel_pending_ticket_cannot_be_accepted() -> None:
    """Semantic lock: the restaurant cannot accept while cancelling."""
    with pytest.raises(UnsupportedStateTransition):
        apply(S.CANCEL_PENDING, A.ACCEPT)


def test_full_lifecycle_on_model() -> None:
    ticket = Ticket(state=S.CREATE_PENDING)
    for action in (A.APPROVE, A.ACCEPT, A.START_PREPARING, A.MARK_READY, A.PICK_UP):
        assert ticket.apply_action(action)
    assert ticket.ticket_state is S.PICKED_UP


@pytest.mark.parametrize("state", [S.CREATE_PENDING, S.ACCEPTED, S.CANCEL_PENDING, S.CANCELLED])
def test_decline_only_from_awaiting_acceptance(state) -> None:
    with pytest.raises(UnsupportedStateTransition):
        apply(state, A.DECLINE)


def test_decline_keeps_first_reason() -> None:
    ticket = Ticket(state=S.AWAITING_ACCEPTANCE)
    assert ticket.decline("OUT_OF_STOCK")
    assert not ticket.decline("TOO_BUSY")
    assert (ticket.ticket_state, ticket.decline_reason) == (S.DECLINED, "OUT_OF_STOCK")
