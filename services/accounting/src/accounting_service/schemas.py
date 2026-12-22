"""Accounting servisinin HTTP şemaları ve ORM → cevap dönüşümü."""

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel

from accounting_service.domain import PaymentState
from accounting_service.models import Payment


class PaymentOut(BaseModel):
    order_id: str
    state: PaymentState
    amount: Decimal
    card_last4: str
    decline_reason: str | None
    created_at: datetime

    @classmethod
    def from_model(cls, payment: Payment) -> "PaymentOut":
        return cls(
            order_id=payment.order_id,
            state=PaymentState(payment.state),
            amount=payment.amount,
            card_last4=payment.card_last4,
            decline_reason=payment.decline_reason,
            created_at=payment.created_at,
        )
