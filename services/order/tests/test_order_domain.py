"""Order domain'i: durum makinesi ve sipariş kuralları (DB'siz unit testler)."""

from decimal import Decimal
from itertools import product

import pytest
from order_service.domain import (
    MAX_QUANTITY,
    TRANSITIONS,
    MenuItemInfo,
    OrderAction,
    OrderErrorCode,
    OrderState,
    OrderValidationError,
    RequestedLine,
    RestaurantMenu,
    UnsupportedStateTransition,
    build_order,
    next_state,
)
from order_service.models import Order

S, A = OrderState, OrderAction

# --------------------------------------------------------------------------- durum makinesi


@pytest.mark.parametrize(
    ("state", "action", "expected"),
    [
        (S.APPROVAL_PENDING, A.APPROVE, S.APPROVED),
        (S.APPROVAL_PENDING, A.REJECT, S.REJECTED),
        (S.APPROVED, A.BEGIN_CANCEL, S.CANCEL_PENDING),
        (S.CANCEL_PENDING, A.CONFIRM_CANCEL, S.CANCELLED),
        (S.CANCEL_PENDING, A.UNDO_CANCEL, S.APPROVED),
    ],
)
def test_valid_transitions(state, action, expected) -> None:
    assert next_state(state, action) is expected


def test_only_documented_transitions_are_allowed() -> None:
    invalid = [(s, a) for s, a in product(S, A) if (s, a) not in TRANSITIONS]
    assert len(invalid) == len(S) * len(A) - 5
    for state, action in invalid:
        with pytest.raises(UnsupportedStateTransition):
            next_state(state, action)


@pytest.mark.parametrize("final", [S.REJECTED, S.CANCELLED])
def test_final_states_accept_nothing(final) -> None:
    for action in A:
        with pytest.raises(UnsupportedStateTransition):
            next_state(final, action)


def test_order_model_methods_follow_state_machine() -> None:
    order = Order(state=S.APPROVAL_PENDING)
    order.approve()
    order.begin_cancel()
    assert order.order_state is S.CANCEL_PENDING
    order.undo_cancel()  # iptal reddedildi (ticket kabul edilmiş)
    assert order.order_state is S.APPROVED
    order.begin_cancel()
    order.confirm_cancel()
    assert order.order_state is S.CANCELLED
    with pytest.raises(UnsupportedStateTransition):
        order.approve()


def test_reject_records_reason_and_cannot_be_approved_later() -> None:
    order = Order(state=S.APPROVAL_PENDING)
    order.reject("CARD_DECLINED")
    assert (order.order_state, order.rejection_reason) == (S.REJECTED, "CARD_DECLINED")
    with pytest.raises(UnsupportedStateTransition):
        order.approve()
    with pytest.raises(UnsupportedStateTransition):
        Order(state=S.APPROVAL_PENDING).begin_cancel()  # onaylanmamış sipariş iptal edilemez


# --------------------------------------------------------------------------- sipariş kuralları

MENU = RestaurantMenu(
    id="r-1",
    name="Lezzet Durağı",
    minimum_order_amount=Decimal("150.00"),
    items={
        "lahmacun": MenuItemInfo("lahmacun", "Lahmacun", Decimal("90.50")),
        "ayran": MenuItemInfo("ayran", "Ayran", Decimal("25.00")),
    },
)


def lines(*pairs: tuple[str, int]) -> list[RequestedLine]:
    return [RequestedLine(item, qty) for item, qty in pairs]


def test_build_order_prices_from_menu() -> None:
    draft = build_order(MENU, lines(("lahmacun", 2), ("ayran", 1)))
    assert [(li.name, li.price, li.quantity) for li in draft.lines] == [
        ("Lahmacun", Decimal("90.50"), 2),
        ("Ayran", Decimal("25.00"), 1),
    ]
    assert draft.total == Decimal("206.00")


def test_duplicate_lines_are_merged_in_first_seen_order() -> None:
    draft = build_order(MENU, lines(("ayran", 1), ("lahmacun", 1), ("ayran", 2), ("lahmacun", 1)))
    assert [(li.menu_item_id, li.quantity) for li in draft.lines] == [
        ("ayran", 3),
        ("lahmacun", 2),
    ]
    assert draft.total == Decimal("256.00")


def test_minimum_amount_is_inclusive() -> None:
    menu = RestaurantMenu("r", "R", Decimal("181.00"), MENU.items)
    assert build_order(menu, lines(("lahmacun", 2))).total == Decimal("181.00")


@pytest.mark.parametrize(
    ("requested", "code"),
    [
        (lines(("pizza", 1)), OrderErrorCode.UNKNOWN_MENU_ITEM),
        (lines(("lahmacun", 1)), OrderErrorCode.BELOW_MINIMUM),  # 90.50 < 150
        (lines(("lahmacun", 0)), OrderErrorCode.INVALID_QUANTITY),
        (lines(("ayran", MAX_QUANTITY), ("ayran", 1)), OrderErrorCode.INVALID_QUANTITY),
        ([], OrderErrorCode.EMPTY_ORDER),
    ],
)
def test_invalid_orders_are_rejected(requested, code) -> None:
    with pytest.raises(OrderValidationError) as exc_info:
        build_order(MENU, requested)
    assert exc_info.value.code is code
