"""Accounting servisinin sorguları (HTTP bilmez). Yetkilendirme saga komutlarıyla (handlers)."""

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
    # Başkasının ödemesi için de NotFound (K83 ile aynı gerekçe).
    if payment is None or payment.consumer_id != consumer_id:
        raise NotFound("Ödeme bulunamadı.")
    return payment
