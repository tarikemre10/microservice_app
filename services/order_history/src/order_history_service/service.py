"""Order History'nin sorguları (findOrderHistory, getOrderDetails).

HTTP bilmez. Okuma modeli zaten birleştirilmiş olduğu için tek bir Mongo sorgusuyla cevap
verilir; diğer servislere istek atılmaz (CQRS). Dokümanlar ham döner, cevaba schemas çevirir.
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
    """Müşterinin siparişleri, en yeni önce. OrderCreated'ı gelmemiş kısmi kayıtlar görünmez."""
    cursor = (
        orders.find({"consumerId": consumer_id}, {"applied": 0, "timeline": 0})
        .sort([("createdAt", DESCENDING), ("_id", DESCENDING)])
        .skip(offset)
        .limit(limit)
    )
    return [doc async for doc in cursor]


async def get_details(orders: AsyncCollection, consumer_id: str, order_id: str) -> dict[str, Any]:
    doc = await orders.find_one({"_id": order_id}, {"applied": 0})
    # Başkasının siparişi için de NotFound (K83).
    if doc is None or doc.get("consumerId") != consumer_id:
        raise NotFound("Sipariş bulunamadı.")
    return doc
