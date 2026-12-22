"""Consumer workflows. The profile is created from UserRegistered (handlers)."""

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
        # Right after registration UserRegistered may not be processed yet (eventual consistency).
        raise NotFound("Müşteri profili henüz oluşmadı.")
    return profile
