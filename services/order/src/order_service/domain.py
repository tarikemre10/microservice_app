"""Order domain: state machine and order creation rules.

Pure Python without DB or HTTP, unit tested directly. The model (`models.Order`) follows the
transition table here and the API applies the order rules through `build_order`. The sagas
use the same transition methods.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum


class OrderState(StrEnum):
    APPROVAL_PENDING = "APPROVAL_PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    CANCEL_PENDING = "CANCEL_PENDING"  # semantic lock: the order is locked while cancelling
    CANCELLED = "CANCELLED"


class OrderAction(StrEnum):
    APPROVE = "approve"  # Create Order Saga succeeded
    REJECT = "reject"  # Create Order Saga failed (compensation)
    BEGIN_CANCEL = "begin_cancel"  # Cancel Order Saga started
    CONFIRM_CANCEL = "confirm_cancel"  # cancellation completed
    UNDO_CANCEL = "undo_cancel"  # cancellation rejected (ticket already accepted): compensation


# Order state machine from docs/messaging.md §6. Any transition not listed is invalid.
TRANSITIONS: Mapping[tuple[OrderState, OrderAction], OrderState] = {
    (OrderState.APPROVAL_PENDING, OrderAction.APPROVE): OrderState.APPROVED,
    (OrderState.APPROVAL_PENDING, OrderAction.REJECT): OrderState.REJECTED,
    (OrderState.APPROVED, OrderAction.BEGIN_CANCEL): OrderState.CANCEL_PENDING,
    (OrderState.CANCEL_PENDING, OrderAction.CONFIRM_CANCEL): OrderState.CANCELLED,
    (OrderState.CANCEL_PENDING, OrderAction.UNDO_CANCEL): OrderState.APPROVED,
}


class UnsupportedStateTransition(Exception):
    def __init__(self, state: OrderState, action: OrderAction) -> None:
        super().__init__(f"{state} durumundaki siparişe '{action}' uygulanamaz.")
        self.state = state
        self.action = action


def next_state(state: OrderState, action: OrderAction) -> OrderState:
    try:
        return TRANSITIONS[(state, action)]
    except KeyError:
        raise UnsupportedStateTransition(state, action) from None


# --- order rules ---

MAX_QUANTITY = 20


class OrderErrorCode(StrEnum):
    EMPTY_ORDER = "EMPTY_ORDER"
    UNKNOWN_MENU_ITEM = "UNKNOWN_MENU_ITEM"
    INVALID_QUANTITY = "INVALID_QUANTITY"
    BELOW_MINIMUM = "BELOW_MINIMUM"


class OrderValidationError(Exception):
    def __init__(self, code: OrderErrorCode, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class MenuItemInfo:
    id: str
    name: str
    price: Decimal


@dataclass(frozen=True)
class RestaurantMenu:
    """Snapshot read from Order's copy of the restaurant menu."""

    id: str
    name: str
    minimum_order_amount: Decimal
    items: Mapping[str, MenuItemInfo]


@dataclass(frozen=True)
class RequestedLine:
    menu_item_id: str
    quantity: int


@dataclass(frozen=True)
class PricedLine:
    menu_item_id: str
    name: str
    price: Decimal
    quantity: int

    @property
    def subtotal(self) -> Decimal:
        return self.price * self.quantity


@dataclass(frozen=True)
class OrderDraft:
    lines: list[PricedLine]
    total: Decimal


def build_order(menu: RestaurantMenu, requested: Iterable[RequestedLine]) -> OrderDraft:
    """Prices the requested items from the menu and applies the order rules.

    - Item names and prices come from the menu copy, not the client (prices cannot be forged).
    - Quantities of the same item on several lines are added up.
    - Each quantity must be 1..MAX_QUANTITY and the total >= the restaurant's minimum order.
    """
    quantities: dict[str, int] = {}  # keeps first-seen order
    for line in requested:
        if line.menu_item_id not in menu.items:
            raise OrderValidationError(
                OrderErrorCode.UNKNOWN_MENU_ITEM,
                f"Ürün bu restoranın menüsünde yok: {line.menu_item_id}",
            )
        if line.quantity < 1:
            raise OrderValidationError(OrderErrorCode.INVALID_QUANTITY, "Miktar en az 1 olmalıdır.")
        quantities[line.menu_item_id] = quantities.get(line.menu_item_id, 0) + line.quantity
    if not quantities:
        raise OrderValidationError(OrderErrorCode.EMPTY_ORDER, "Sipariş en az bir ürün içermeli.")

    lines: list[PricedLine] = []
    for item_id, quantity in quantities.items():
        item = menu.items[item_id]
        if quantity > MAX_QUANTITY:
            raise OrderValidationError(
                OrderErrorCode.INVALID_QUANTITY,
                f"Bir üründen en fazla {MAX_QUANTITY} adet sipariş verilebilir: {item.name}",
            )
        lines.append(PricedLine(item.id, item.name, item.price, quantity))

    total = sum((line.subtotal for line in lines), Decimal("0.00"))
    if total < menu.minimum_order_amount:
        raise OrderValidationError(
            OrderErrorCode.BELOW_MINIMUM,
            f"Sipariş toplamı ({total}) minimum sipariş tutarının "
            f"({menu.minimum_order_amount}) altında.",
        )
    return OrderDraft(lines=lines, total=total)
