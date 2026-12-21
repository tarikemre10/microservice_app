"""Order servisinin HTTP uçları: sipariş oluşturma ve sorgulama (müşteri).

Sipariş `APPROVAL_PENDING` durumunda oluşur ve aynı transaction'da `OrderCreated` yayınlanır.
Onay/red Create Order Saga'nın işidir (Aşama 8).
"""

import logging
import re
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, HTTPException, Response, status
from fd_common import get_session
from fd_common.messaging import publish_event
from fd_common.security import CurrentUser, Role, require_roles
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from order_service.domain import (
    MAX_QUANTITY,
    OrderState,
    OrderValidationError,
    RequestedLine,
    build_order,
)
from order_service.models import Order, OrderLineItem, ReplicaRestaurant

EVENTS_TOPIC = "order.events"
logger = logging.getLogger("order")
router = APIRouter(tags=["orders"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]
CustomerDep = Annotated[CurrentUser, Depends(require_roles(Role.CUSTOMER))]
IdempotencyKey = Annotated[
    str | None, Header(alias="Idempotency-Key", min_length=1, max_length=100)
]

_CARD_SEPARATORS = re.compile(r"[\s-]")


# --------------------------------------------------------------------------- şemalar


class LineItemIn(BaseModel):
    menu_item_id: str = Field(min_length=1, max_length=36)
    quantity: int = Field(ge=1, le=MAX_QUANTITY)


class OrderCreate(BaseModel):
    restaurant_id: str = Field(min_length=1, max_length=36)
    line_items: list[LineItemIn] = Field(min_length=1, max_length=50)
    delivery_address: str = Field(min_length=1, max_length=500)
    # Yalnızca doğrulanır ve son 4 hanesi alınır; tam numara hiçbir yerde saklanmaz.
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
    created_at: datetime


def _out(order: Order) -> OrderOut:
    return OrderOut(
        id=order.id,
        state=order.order_state,
        restaurant_id=order.restaurant_id,
        restaurant_name=order.restaurant_name,
        line_items=[
            LineItemOut(
                menu_item_id=li.menu_item_id, name=li.name, price=li.price, quantity=li.quantity
            )
            for li in order.line_items
        ],
        total=order.total,
        delivery_address=order.delivery_address,
        card_last4=order.card_last4,
        rejection_reason=order.rejection_reason,
        created_at=order.created_at,
    )


def _order_created_payload(order: Order) -> dict[str, Any]:
    """docs/messaging.md §5. Para ondalık metin olarak taşınır; kart bilgisi event'e girmez."""
    return {
        "orderId": order.id,
        "consumerId": order.consumer_id,
        "restaurantId": order.restaurant_id,
        "restaurantName": order.restaurant_name,
        "lineItems": [
            {
                "menuItemId": li.menu_item_id,
                "name": li.name,
                "price": str(li.price),
                "quantity": li.quantity,
            }
            for li in order.line_items
        ],
        "total": str(order.total),
        "deliveryAddress": order.delivery_address,
    }


async def _find_by_key(session: AsyncSession, consumer_id: str, key: str) -> Order | None:
    return await session.scalar(
        select(Order).where(Order.consumer_id == consumer_id, Order.idempotency_key == key)
    )


# --------------------------------------------------------------------------- uçlar


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_order(
    body: OrderCreate,
    user: CustomerDep,
    session: SessionDep,
    response: Response,
    idempotency_key: IdempotencyKey = None,
) -> OrderOut:
    """Siparişi oluşturur (createOrder).

    `Idempotency-Key` gönderilirse aynı müşterinin aynı anahtarla tekrar gelen isteği yeni
    sipariş açmaz; ilk sipariş 200 ile döner (ağ hatası sonrası yeniden deneme güvenlidir).
    """
    if idempotency_key:
        existing = await _find_by_key(session, user.id, idempotency_key)
        if existing is not None:
            response.status_code = status.HTTP_200_OK
            return _out(existing)

    restaurant = await session.get(ReplicaRestaurant, body.restaurant_id)
    if restaurant is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Restoran bulunamadı.")
    try:
        draft = build_order(
            restaurant.to_domain(),
            [RequestedLine(li.menu_item_id, li.quantity) for li in body.line_items],
        )
    except OrderValidationError as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, {"code": exc.code, "message": exc.message}
        ) from exc

    order = Order(
        consumer_id=user.id,
        restaurant_id=restaurant.id,
        restaurant_name=restaurant.name,
        state=OrderState.APPROVAL_PENDING,
        delivery_address=body.delivery_address.strip(),
        total=draft.total,
        card_last4=body.card_number[-4:],
        idempotency_key=idempotency_key,
        line_items=[
            OrderLineItem(
                position=i,
                menu_item_id=line.menu_item_id,
                name=line.name,
                price=line.price,
                quantity=line.quantity,
            )
            for i, line in enumerate(draft.lines)
        ],
    )
    session.add(order)
    try:
        await session.flush()  # unique ihlali (aynı anahtar) burada yakalanır
        publish_event(
            session, EVENTS_TOPIC, "OrderCreated", _order_created_payload(order), key=order.id
        )
        await session.commit()
    except IntegrityError:
        # Aynı Idempotency-Key ile eşzamanlı iki istek: kazanan siparişi döndür.
        await session.rollback()
        existing = (
            await _find_by_key(session, user.id, idempotency_key) if idempotency_key else None
        )
        if existing is None:
            raise
        response.status_code = status.HTTP_200_OK
        return _out(existing)
    await session.refresh(order, ["created_at"])
    logger.info("order created", extra={"order_id": order.id, "total": str(order.total)})
    return _out(order)


@router.get("/{order_id}")
async def get_order(order_id: str, user: CustomerDep, session: SessionDep) -> OrderOut:
    order = await session.get(Order, order_id)
    # Başkasının siparişi için de 404: siparişin var olduğu belli edilmez.
    if order is None or order.consumer_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Sipariş bulunamadı.")
    return _out(order)
