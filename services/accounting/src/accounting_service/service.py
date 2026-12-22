"""Accounting queries. Authorization itself happens through saga commands (handlers)."""

from sqlalchemy.ext.asyncio import AsyncSession

from accounting_service.models import Payment


class ServiceError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class NotFound(ServiceError):
    pass


async def get_payment(session: AsyncSession, consumer_id: str, order_id: str) -> Payment:
    payment = await session.get(Payment, order_id)
    # NotFound for someone else's payment too, so its existence is not revealed.
    if payment is None or payment.consumer_id != consumer_id:
        raise NotFound("Ödeme bulunamadı.")
    return payment
