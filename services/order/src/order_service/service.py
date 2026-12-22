"""Order workflows (createOrder, getOrder, cancelOrder).

Errors are raised as `ServiceError` subclasses or domain errors (`OrderValidationError`);
api.py picks the HTTP status. The transaction ends here: the order, `OrderCreated` and the
saga's first command are committed together.
"""

import logging

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from order_service import events
from order_service.domain import OrderState, RequestedLine, UnsupportedStateTransition, build_order
from order_service.models import Order, OrderLineItem, ReplicaRestaurant
from order_service.saga import CANCEL_ORDER, CREATE_ORDER, saga_manager
from order_service.schemas import OrderCreate

logger = logging.getLogger("order")


class ServiceError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class NotFound(ServiceError):
    pass


class Conflict(ServiceError):
    pass


async def _find_by_key(session: AsyncSession, consumer_id: str, key: str) -> Order | None:
    return await session.scalar(
        select(Order).where(Order.consumer_id == consumer_id, Order.idempotency_key == key)
    )


async def create_order(
    session: AsyncSession, consumer_id: str, data: OrderCreate, idempotency_key: str | None
) -> tuple[Order, bool]:
    """Creates the order and starts the Create Order Saga. Returns `(order, created)`.

    A repeated request from the same customer with the same `Idempotency-Key` returns the first
    order (`created` = False). Prices come from the menu copy, not the client (`build_order`).
    """
    if idempotency_key:
        existing = await _find_by_key(session, consumer_id, idempotency_key)
        if existing is not None:
            return existing, False

    restaurant = await session.get(ReplicaRestaurant, data.restaurant_id)
    if restaurant is None:
        raise NotFound("Restoran bulunamadı.")
    draft = build_order(  # OrderValidationError on a rule violation
        restaurant.to_domain(),
        [RequestedLine(li.menu_item_id, li.quantity) for li in data.line_items],
    )

    order = Order(
        consumer_id=consumer_id,
        restaurant_id=restaurant.id,
        restaurant_name=restaurant.name,
        state=OrderState.APPROVAL_PENDING,
        delivery_address=data.delivery_address,
        total=draft.total,
        card_last4=data.card_number[-4:],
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
        await session.flush()  # a unique violation (same key) is caught here
        events.order_created(session, order)
        # The Create Order Saga starts in the same transaction: its first command (VerifyConsumer)
        # goes to the outbox.
        await saga_manager.start(session, CREATE_ORDER, order)
        await session.commit()
    except IntegrityError:
        # Two concurrent requests with the same Idempotency-Key: return the winner's order.
        await session.rollback()
        existing = (
            await _find_by_key(session, consumer_id, idempotency_key) if idempotency_key else None
        )
        if existing is None:
            raise
        return existing, False
    await session.refresh(order, ["created_at"])
    logger.info("order created", extra={"order_id": order.id, "total": str(order.total)})
    return order, True


async def _my_order(
    session: AsyncSession, consumer_id: str, order_id: str, lock: bool = False
) -> Order:
    order = await session.get(Order, order_id, with_for_update=lock)
    # NotFound for someone else's order too, so its existence is not revealed.
    if order is None or order.consumer_id != consumer_id:
        raise NotFound("Sipariş bulunamadı.")
    return order


async def get_order(session: AsyncSession, consumer_id: str, order_id: str) -> Order:
    return await _my_order(session, consumer_id, order_id)


async def cancel_order(session: AsyncSession, consumer_id: str, order_id: str) -> Order:
    """Starts the Cancel Order Saga; the order becomes CANCEL_PENDING immediately (async result)."""
    order = await _my_order(session, consumer_id, order_id, lock=True)  # concurrent cancels
    try:
        await saga_manager.start(session, CANCEL_ORDER, order)
    except UnsupportedStateTransition as exc:
        raise Conflict("Yalnızca onaylanmış sipariş iptal edilebilir.") from exc
    await session.commit()
    logger.info("order cancel requested", extra={"order_id": order.id})
    return order
