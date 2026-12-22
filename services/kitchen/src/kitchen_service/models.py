"""Kitchen models: the Ticket aggregate and the restaurant ownership copy."""

from datetime import UTC, datetime

from fd_common import Base
from fd_common.messaging import OutboxMessage, ProcessedMessage  # registers the tables
from sqlalchemy import DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from kitchen_service.domain import TicketAction, TicketState, apply


class Ticket(Base):
    """Root of the Ticket aggregate; id = order id.

    State changes only through `apply_action`.
    """

    __tablename__ = "tickets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    restaurant_id: Mapped[str] = mapped_column(String(36), index=True)
    state: Mapped[str] = mapped_column(String(32))
    ready_by: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decline_reason: Mapped[str | None] = mapped_column(String(32))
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
        """Applies the transition; True if the state changed (False for a repeated action)."""
        new_state, changed = apply(self.ticket_state, action)
        self.state = new_state
        return changed

    def accept(self, ready_by: datetime) -> bool:
        """Accepts the order; ready time and accept time are set on the first accept only."""
        changed = self.apply_action(TicketAction.ACCEPT)
        if changed:
            self.ready_by = ready_by
            self.accepted_at = datetime.now(UTC)
        return changed

    def decline(self, reason: str) -> bool:
        """Declines the order before accepting it; the reason is kept for the history."""
        changed = self.apply_action(TicketAction.DECLINE)
        if changed:
            self.decline_reason = reason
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
    """Copy of restaurant ownership (RestaurantCreated): decides who manages a ticket."""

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
