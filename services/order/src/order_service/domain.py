"""Order domain'i: durum makinesi ve sipariş oluşturma kuralları.

Bu modül veritabanını ve HTTP'yi bilmez; saf Python'dur ve doğrudan unit test edilir.
Model (`models.Order`) geçişleri buradaki tabloya göre yapar, API sipariş kurallarını
`build_order` ile uygular. Saga (Aşama 8) aynı geçiş metotlarını kullanır.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum


class OrderState(StrEnum):
    APPROVAL_PENDING = "APPROVAL_PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    CANCEL_PENDING = "CANCEL_PENDING"  # semantic lock: iptal sürerken sipariş kilitli
    CANCELLED = "CANCELLED"


class OrderAction(StrEnum):
    APPROVE = "approve"  # Create Order Saga başarılı
    REJECT = "reject"  # Create Order Saga başarısız (compensation)
    BEGIN_CANCEL = "begin_cancel"  # Cancel Order Saga başladı
    CONFIRM_CANCEL = "confirm_cancel"  # iptal tamamlandı
    UNDO_CANCEL = "undo_cancel"  # iptal reddedildi (ticket kabul edilmiş): compensation


# docs/messaging.md §6'daki Order durum makinesi. Tabloda olmayan her geçiş geçersizdir.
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


# --------------------------------------------------------------------------- sipariş kuralları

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
    """Order servisinin restoran menüsü kopyasından (replica) okunan anlık görüntü."""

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
    """İstenen kalemleri menüye göre fiyatlar ve sipariş kurallarını uygular.

    - Ürün ad ve fiyatı istemciden değil menü kopyasından alınır (fiyat manipüle edilemez).
    - Aynı ürün birden fazla satırda gelirse miktarlar toplanır.
    - Her ürünün miktarı 1..MAX_QUANTITY, toplam ≥ restoranın minimum sipariş tutarı olmalıdır.
    """
    quantities: dict[str, int] = {}  # ilk geliş sırası korunur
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
