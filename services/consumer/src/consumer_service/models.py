"""Consumer servisinin veritabanı modelleri."""

from datetime import datetime

from fd_common import Base
from fd_common.messaging import OutboxMessage, ProcessedMessage  # metadata'ya kaydolsunlar
from sqlalchemy import Boolean, DateTime, String, func, true
from sqlalchemy.orm import Mapped, mapped_column


class Consumer(Base):
    """Müşteri profili. id, auth servisindeki kullanıcının id'sidir (UserRegistered ile gelir)."""

    __tablename__ = "consumers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    email: Mapped[str] = mapped_column(String(255))
    # Askıdaki müşteri sipariş veremez (VerifyConsumer FAILURE döner).
    active: Mapped[bool] = mapped_column(Boolean, server_default=true(), default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


__all__ = ["Base", "Consumer", "OutboxMessage", "ProcessedMessage"]
