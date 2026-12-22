import uuid
from datetime import datetime
from decimal import Decimal

from fd_common import Base
from fd_common.messaging import OutboxMessage, ProcessedMessage  # registers the tables
from sqlalchemy import DateTime, ForeignKey, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship


def _uuid() -> str:
    return str(uuid.uuid4())


class Restaurant(Base):
    __tablename__ = "restaurants"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    # Each restaurant user has a single restaurant.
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
        """Menu sorted by name. After create/edit the in-memory list is in insertion order;
        responses and events should always see the same order.
        """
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
