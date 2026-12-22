import re
from datetime import datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints, field_validator

from order_service.domain import MAX_QUANTITY, OrderState
from order_service.models import Order

_CARD_SEPARATORS = re.compile(r"[\s-]")
# Cannot be empty after stripping: an address of "   " gets 422.
Address = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class LineItemIn(BaseModel):
    menu_item_id: str = Field(min_length=1, max_length=36)
    quantity: int = Field(ge=1, le=MAX_QUANTITY)


class OrderCreate(BaseModel):
    restaurant_id: str = Field(min_length=1, max_length=36)
    line_items: list[LineItemIn] = Field(min_length=1, max_length=50)
    delivery_address: Address
    # Only validated and reduced to the last 4 digits; the full number is never stored.
    card_number: str = Field(max_length=32)

    @field_validator("card_number")
    @classmethod
    def _card_digits(cls, value: str) -> str:
        digits = _CARD_SEPARATORS.sub("", value)
        if not (digits.isascii() and digits.isdigit() and len(digits) == 16):
            raise ValueError("Kart numarası 16 haneden oluşmalıdır.")
        return digits


class LineItemOut(BaseModel):
    menu_item_id: str
    name: str
    price: Decimal
    quantity: int


class OrderOut(BaseModel):
    id: str
    state: OrderState
    restaurant_id: str
    restaurant_name: str
    line_items: list[LineItemOut]
    total: Decimal
    delivery_address: str
    card_last4: str
    rejection_reason: str | None
    cancel_rejection_reason: str | None
    decline_reason: str | None
    created_at: datetime

    @classmethod
    def from_model(cls, order: Order) -> "OrderOut":
        return cls(
            id=order.id,
            state=order.order_state,
            restaurant_id=order.restaurant_id,
            restaurant_name=order.restaurant_name,
            line_items=[
                LineItemOut(
                    menu_item_id=li.menu_item_id,
                    name=li.name,
                    price=li.price,
                    quantity=li.quantity,
                )
                for li in order.line_items
            ],
            total=order.total,
            delivery_address=order.delivery_address,
            card_last4=order.card_last4,
            rejection_reason=order.rejection_reason,
            cancel_rejection_reason=order.cancel_rejection_reason,
            decline_reason=order.decline_reason,
            created_at=order.created_at,
        )
