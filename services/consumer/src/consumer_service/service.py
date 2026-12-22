"""Consumer servisinin iş akışları (HTTP bilmez). Profil, UserRegistered ile oluşur (handlers)."""

from sqlalchemy.ext.asyncio import AsyncSession

from consumer_service.models import Consumer


class ServiceError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class NotFound(ServiceError):
    pass


async def get_profile(session: AsyncSession, consumer_id: str) -> Consumer:
    profile = await session.get(Consumer, consumer_id)
    if profile is None:
        # Kayıttan hemen sonra UserRegistered henüz işlenmemiş olabilir (eventual consistency).
        raise NotFound("Müşteri profili henüz oluşmadı.")
    return profile
