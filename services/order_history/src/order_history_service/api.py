"""Order History'nin HTTP uçları (findOrderHistory, getOrderDetails). Yalnızca müşteri rolü.

Okuma modeli zaten birleştirilmiş olduğu için tek bir Mongo sorgusuyla cevap verilir; diğer
servislere istek atılmaz (CQRS).
"""

from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fd_common.security import CurrentUser, Role, require_roles
from pydantic import BaseModel
from pymongo import DESCENDING
from pymongo.asynchronous.collection import AsyncCollection

from order_history_service.status import display_status

router = APIRouter(tags=["order-history"])
CustomerDep = Annotated[CurrentUser, Depends(require_roles(Role.CUSTOMER))]


def get_orders(request: Request) -> AsyncCollection:
    return request.app.state.orders


OrdersDep = Annotated[AsyncCollection, Depends(get_orders)]


class LineItem(BaseModel):
    menu_item_id: str
    name: str
    price: str
    quantity: int


class TimelineEntry(BaseModel):
    type: str
    at: datetime


class StatusOut(BaseModel):
    code: str
    label: str


class OrderHistoryItem(BaseModel):
    order_id: str
    restaurant_id: str | None
    restaurant_name: str | None
    line_items: list[LineItem]
    total: str | None
    delivery_address: str | None
    status: StatusOut
    courier: str | None
    ready_by: str | None
    rejection_reason: str | None
    created_at: datetime | None
    updated_at: datetime | None


class OrderHistoryDetail(OrderHistoryItem):
    timeline: list[TimelineEntry]


def _item(doc: dict[str, Any]) -> dict[str, Any]:
    shown = display_status(doc)
    return {
        "order_id": doc["_id"],
        "restaurant_id": doc.get("restaurantId"),
        "restaurant_name": doc.get("restaurantName"),
        "line_items": [
            LineItem(
                menu_item_id=li["menuItemId"],
                name=li["name"],
                price=li["price"],
                quantity=li["quantity"],
            )
            for li in doc.get("lineItems", [])
        ],
        "total": doc.get("total"),
        "delivery_address": doc.get("deliveryAddress"),
        "status": StatusOut(code=shown.code, label=shown.label),
        "courier": shown.courier,
        "ready_by": doc.get("readyBy"),
        "rejection_reason": doc.get("rejectionReason"),
        "created_at": doc.get("createdAt"),
        "updated_at": doc.get("updatedAt"),
    }


@router.get("")
async def find_order_history(
    user: CustomerDep,
    orders: OrdersDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[OrderHistoryItem]:
    """Müşterinin siparişleri, en yeni önce. OrderCreated'ı gelmemiş kısmi kayıtlar görünmez."""
    cursor = (
        orders.find({"consumerId": user.id}, {"applied": 0, "timeline": 0})
        .sort([("createdAt", DESCENDING), ("_id", DESCENDING)])
        .skip(offset)
        .limit(limit)
    )
    return [OrderHistoryItem(**_item(doc)) async for doc in cursor]


@router.get("/{order_id}")
async def get_order_details(
    order_id: str, user: CustomerDep, orders: OrdersDep
) -> OrderHistoryDetail:
    doc = await orders.find_one({"_id": order_id}, {"applied": 0})
    # Başkasının siparişi için de 404 (K83).
    if doc is None or doc.get("consumerId") != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Sipariş bulunamadı.")
    timeline = sorted(doc.get("timeline", []), key=lambda e: e["at"])
    return OrderHistoryDetail(**_item(doc), timeline=[TimelineEntry(**e) for e in timeline])
