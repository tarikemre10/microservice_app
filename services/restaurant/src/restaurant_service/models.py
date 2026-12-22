"""Restaurant servisinin veritabanı modelleri."""

import uuid
from datetime import datetime
from decimal import Decimal

from fd_common import Base
from fd_common.messaging import OutboxMessage, ProcessedMessage  # metadata'ya kaydolsunlar
from sqlalchemy import DateTime, ForeignKey, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship


def _uuid() -> str:
    return str(uuid.uuid4())


class Restaurant(Base):
    __tablename__ = "restaurants"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    # Her restoran kullanıcısının tek restoranı olur.
    owner_user_id: Mapped[str] = mapped_column(String(36), unique=True)
    name: Mapped[str] = mapped_column(String(255))
    address: Mapped[str] = mapped_column(String(500))
    minimum_order_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    menu: Mapped[list["MenuItem"]] = relationship(
        back_populates="restaurant",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    def sorted_menu(self) -> list["MenuItem"]:
        """Menü isme göre. Oluşturma/düzenleme sonrası bellekteki liste ekleme sırasındadır;
        cevaplar ve event'ler hep aynı sırayı görsün."""
        return sorted(self.menu, key=lambda m: (m.name.casefold(), m.id))


class MenuItem(Base):
    __tablename__ = "menu_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    restaurant_id: Mapped[str] = mapped_column(
        ForeignKey("restaurants.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(255))
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))

    restaurant: Mapped[Restaurant] = relationship(back_populates="menu")


__all__ = ["Base", "MenuItem", "OutboxMessage", "ProcessedMessage", "Restaurant"]
