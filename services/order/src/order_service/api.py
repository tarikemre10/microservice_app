"""HTTP endpoints of Order: create, get and cancel orders (customer)."""

from typing import Annotated, NoReturn

from fastapi import APIRouter, Depends, Header, HTTPException, Response, status
from fd_common import get_session
from fd_common.security import CurrentUser, Role, require_roles
from sqlalchemy.ext.asyncio import AsyncSession

from order_service import service
from order_service.domain import OrderValidationError
from order_service.schemas import OrderCreate, OrderOut

router = APIRouter(tags=["orders"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]
CustomerDep = Annotated[CurrentUser, Depends(require_roles(Role.CUSTOMER))]
IdempotencyKey = Annotated[
    str | None, Header(alias="Idempotency-Key", min_length=1, max_length=100)
]

_STATUS: dict[type[service.ServiceError], int] = {
    service.NotFound: status.HTTP_404_NOT_FOUND,
    service.Conflict: status.HTTP_409_CONFLICT,
}


def _to_http(exc: service.ServiceError | OrderValidationError) -> NoReturn:
    if isinstance(exc, OrderValidationError):
        detail = {"code": exc.code, "message": exc.message}
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail) from exc
    raise HTTPException(_STATUS[type(exc)], exc.message) from exc


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_order(
    body: OrderCreate,
    user: CustomerDep,
    session: SessionDep,
    response: Response,
    idempotency_key: IdempotencyKey = None,
) -> OrderOut:
    """Creates the order (createOrder).

    With an `Idempotency-Key`, a repeated request from the same customer with the same key does
    not create a new order; the first one is returned with 200 (safe retry after network errors).
    """
    try:
        order, created = await service.create_order(session, user.id, body, idempotency_key)
    except (service.ServiceError, OrderValidationError) as exc:
        _to_http(exc)
    if not created:
        response.status_code = status.HTTP_200_OK
    return OrderOut.from_model(order)


@router.get("/{order_id}")
async def get_order(order_id: str, user: CustomerDep, session: SessionDep) -> OrderOut:
    try:
        return OrderOut.from_model(await service.get_order(session, user.id, order_id))
    except service.ServiceError as exc:
        _to_http(exc)


@router.post("/{order_id}/cancel", status_code=status.HTTP_202_ACCEPTED)
async def cancel_order(order_id: str, user: CustomerDep, session: SessionDep) -> OrderOut:
    """cancelOrder: starts the Cancel Order Saga; the order becomes CANCEL_PENDING immediately.

    The result is asynchronous (202): when the saga ends the order is CANCELLED, or back to
    APPROVED with `cancel_rejection_reason` set if the restaurant had already accepted it.
    """
    try:
        return OrderOut.from_model(await service.cancel_order(session, user.id, order_id))
    except service.ServiceError as exc:
        _to_http(exc)
