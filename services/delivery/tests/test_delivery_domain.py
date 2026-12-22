"""Delivery state machine (unit tests without a DB)."""

from itertools import product

import pytest
from delivery_service.domain import (
    TARGET,
    TRANSITIONS,
    DeliveryAction,
    DeliveryState,
    TicketNotReady,
    UnsupportedStateTransition,
    apply,
    check_pickup,
)
from delivery_service.models import Courier, Delivery

S, A = DeliveryState, DeliveryAction


@pytest.mark.parametrize(("transition", "expected"), TRANSITIONS.items())
def test_documented_transitions(transition, expected) -> None:
    assert apply(*transition) == (expected, True)


def test_repeat_is_no_op_and_others_are_rejected() -> None:
    for action, target in TARGET.items():
        assert apply(target, action) == (target, False)
    for state, action in product(S, A):
        if (state, action) not in TRANSITIONS and TARGET[action] != state:
            with pytest.raises(UnsupportedStateTransition):
                apply(state, action)


def test_pickup_requires_ready_ticket() -> None:
    with pytest.raises(TicketNotReady):
        check_pickup(S.COURIER_ASSIGNED, ready_for_pickup=False)
    check_pickup(S.COURIER_ASSIGNED, ready_for_pickup=True)
    check_pickup(S.PICKED_UP, ready_for_pickup=True)  # repeat


def test_delivery_lifecycle_on_model() -> None:
    courier = Courier(id="k-1", name="Ali", available=True)
    delivery = Delivery(state=S.WAITING_FOR_COURIER, ready_for_pickup=False)
    delivery.assign(courier)
    assert (delivery.state, delivery.courier_id) == (S.COURIER_ASSIGNED, "k-1")
    with pytest.raises(TicketNotReady):
        delivery.pick_up()
    delivery.ready_for_pickup = True
    assert delivery.pick_up() and not delivery.pick_up()
    assert delivery.deliver() and delivery.delivered_at is not None
    with pytest.raises(UnsupportedStateTransition):
        delivery.assign(courier)


def test_release_before_pickup_only() -> None:
    courier = Courier(id="k-1", name="Ali", available=True)
    delivery = Delivery(state=S.WAITING_FOR_COURIER, ready_for_pickup=True)
    delivery.assign(courier)
    assert delivery.release()
    assert (delivery.delivery_state, delivery.courier_id) == (S.WAITING_FOR_COURIER, None)
    delivery.assign(courier)
    delivery.pick_up()
    with pytest.raises(UnsupportedStateTransition):
        delivery.release()
