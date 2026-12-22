"""Order domain events (order.events). Key = orderId, so their order is kept."""

from typing import Any

from fd_common.messaging import publish_event
from sqlalchemy.ext.asyncio import AsyncSession

from order_service.models import Order

EVENTS_TOPIC = "order.events"


def _publish(session: AsyncSession, order: Order, type: str, payload: dict[str, Any]) -> None:
    publish_event(session, EVENTS_TOPIC, type, {"orderId": order.id, **payload}, key=order.id)


def order_created(session: AsyncSession, order: Order) -> None:
    """docs/messaging.md §5. Money is sent as a decimal string; card data never goes into events."""
    _publish(
        session,
        order,
        "OrderCreated",
        {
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
        },
    )


def order_approved(session: AsyncSession, order: Order) -> None:
    _publish(session, order, "OrderApproved", {})


def order_rejected(session: AsyncSession, order: Order) -> None:
    _publish(session, order, "OrderRejected", {"reason": order.rejection_reason})


def order_cancelled(session: AsyncSession, order: Order) -> None:
    _publish(session, order, "OrderCancelled", {"declineReason": order.decline_reason})
