"""Order History'nin HTTP uçları (findOrderHistory, getOrderDetails). Yalnızca müşteri rolü.

Yalnızca HTTP katmanıdır: sorguyu service.py'ye bırakır, dokümanı schemas ile cevaba çevirir.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fd_common.security import CurrentUser, Role, require_roles
from pymongo.asynchronous.collection import AsyncCollection

from order_history_service import service
from order_history_service.schemas import OrderHistoryDetail, OrderHistoryItem

router = APIRouter(tags=["order-history"])
CustomerDep = Annotated[CurrentUser, Depends(require_roles(Role.CUSTOMER))]


def get_orders(request: Request) -> AsyncCollection:
    return request.app.state.orders


OrdersDep = Annotated[AsyncCollection, Depends(get_orders)]


@router.get("")
async def find_order_history(
    user: CustomerDep,
    orders: OrdersDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[OrderHistoryItem]:
    """Müşterinin siparişleri, en yeni önce."""
    docs = await service.find_history(orders, user.id, limit, offset)
    return [OrderHistoryItem.from_doc(doc) for doc in docs]


@router.get("/{order_id}")
async def get_order_details(
    order_id: str, user: CustomerDep, orders: OrdersDep
) -> OrderHistoryDetail:
    try:
        doc = await service.get_details(orders, user.id, order_id)
    except service.NotFound as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, exc.message) from exc
    return OrderHistoryDetail.from_doc(doc)
