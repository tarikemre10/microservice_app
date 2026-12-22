"""Kitchen servisinin veritabanı modelleri: Ticket aggregate'i ve restoran sahipliği kopyası."""

from datetime import UTC, datetime

from fd_common import Base
from fd_common.messaging import OutboxMessage, ProcessedMessage  # metadata'ya kaydolsunlar
from sqlalchemy import DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from kitchen_service.domain import TicketAction, TicketState, apply


class Ticket(Base):
    """Ticket aggregate'inin kökü; id = siparişin id'si (K84).

    Durum yalnızca `apply_action` ile değişir.
    """

    __tablename__ = "tickets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    restaurant_id: Mapped[str] = mapped_column(String(36), index=True)
    state: Mapped[str] = mapped_column(String(32))
    ready_by: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    line_items: Mapped[list["TicketLineItem"]] = relationship(
        back_populates="ticket",
        cascade="all, delete-orphan",
        lazy="selectin",
        order_by="TicketLineItem.position",
    )

    @property
    def ticket_state(self) -> TicketState:
        return TicketState(self.state)

    def apply_action(self, action: TicketAction) -> bool:
        """Geçişi uygular; durum değiştiyse True (tekrar gelen eylemde False)."""
        new_state, changed = apply(self.ticket_state, action)
        self.state = new_state
        return changed

    def accept(self, ready_by: datetime) -> bool:
        """Restoran siparişi kabul eder; hazır olma saati ve kabul anı ilk kabulde yazılır."""
        changed = self.apply_action(TicketAction.ACCEPT)
        if changed:
            self.ready_by = ready_by
            self.accepted_at = datetime.now(UTC)
        return changed


class TicketLineItem(Base):
    __tablename__ = "ticket_line_items"

    ticket_id: Mapped[str] = mapped_column(
        ForeignKey("tickets.id", ondelete="CASCADE"), primary_key=True
    )
    menu_item_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    position: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(255))
    quantity: Mapped[int] = mapped_column(Integer)

    ticket: Mapped[Ticket] = relationship(back_populates="line_items")


class KitchenRestaurant(Base):
    """Restoran sahipliği kopyası (RestaurantCreated): ticket'ı kimin yöneteceğini belirler."""

    __tablename__ = "kitchen_restaurants"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    owner_user_id: Mapped[str] = mapped_column(String(36), unique=True)


__all__ = [
    "Base",
    "KitchenRestaurant",
    "OutboxMessage",
    "ProcessedMessage",
    "Ticket",
    "TicketLineItem",
]
