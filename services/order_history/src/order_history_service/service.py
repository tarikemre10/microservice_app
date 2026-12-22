"""Order History queries (findOrderHistory, getOrderDetails).

The read model is already joined, so a single Mongo query answers each request without calling
other services (CQRS).
"""

from typing import Any

from pymongo import DESCENDING
from pymongo.asynchronous.collection import AsyncCollection


class ServiceError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class NotFound(ServiceError):
    pass


async def find_history(
    orders: AsyncCollection, consumer_id: str, limit: int, offset: int
) -> list[dict[str, Any]]:
    """The customer's orders, newest first. Partial records without OrderCreated are hidden."""
    cursor = (
        orders.find({"consumerId": consumer_id}, {"applied": 0, "timeline": 0})
        .sort([("createdAt", DESCENDING), ("_id", DESCENDING)])
        .skip(offset)
        .limit(limit)
    )
    return [doc async for doc in cursor]


async def get_details(orders: AsyncCollection, consumer_id: str, order_id: str) -> dict[str, Any]:
    doc = await orders.find_one({"_id": order_id}, {"applied": 0})
    # NotFound for someone else's order too.
    if doc is None or doc.get("consumerId") != consumer_id:
        raise NotFound("Sipariş bulunamadı.")
    return doc
