"""Accounting servisinin HTTP uçları: müşterinin ödeme durumunu görmesi (bilgi amaçlı).

Yalnızca HTTP katmanıdır; sorgu service.py'dedir.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fd_common import get_session
from fd_common.security import CurrentUser, Role, require_roles
from sqlalchemy.ext.asyncio import AsyncSession

from accounting_service import service
from accounting_service.schemas import PaymentOut

router = APIRouter(tags=["accounting"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]
CustomerDep = Annotated[CurrentUser, Depends(require_roles(Role.CUSTOMER))]


@router.get("/payments/{order_id}")
async def get_payment(order_id: str, user: CustomerDep, session: SessionDep) -> PaymentOut:
    try:
        return PaymentOut.from_model(await service.get_payment(session, user.id, order_id))
    except service.NotFound as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, exc.message) from exc
