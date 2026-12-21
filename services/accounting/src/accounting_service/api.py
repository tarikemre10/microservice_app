"""Accounting servisinin HTTP uçları: müşterinin ödeme durumunu görmesi (bilgi amaçlı)."""

from datetime import datetime
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fd_common import get_session
from fd_common.security import CurrentUser, Role, require_roles
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from accounting_service.domain import PaymentState
from accounting_service.models import Payment

router = APIRouter(tags=["accounting"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]
CustomerDep = Annotated[CurrentUser, Depends(require_roles(Role.CUSTOMER))]


class PaymentOut(BaseModel):
    order_id: str
    state: PaymentState
    amount: Decimal
    card_last4: str
    decline_reason: str | None
    created_at: datetime


@router.get("/payments/{order_id}")
async def get_payment(order_id: str, user: CustomerDep, session: SessionDep) -> PaymentOut:
    payment = await session.get(Payment, order_id)
    # Başkasının ödemesi için de 404 (K83 ile aynı gerekçe).
    if payment is None or payment.consumer_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ödeme bulunamadı.")
    return PaymentOut(
        order_id=payment.order_id,
        state=PaymentState(payment.state),
        amount=payment.amount,
        card_last4=payment.card_last4,
        decline_reason=payment.decline_reason,
        created_at=payment.created_at,
    )
