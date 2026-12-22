"""Order models: the Order aggregate, saga state and the restaurant menu copy."""

import uuid
from datetime import datetime
from decimal import Decimal

from fd_common import Base
from fd_common.messaging import OutboxMessage, ProcessedMessage  # registers the tables
from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from order_service.domain import (
    MenuItemInfo,
    OrderAction,
    OrderState,
    RestaurantMenu,
    next_state,
)


def _uuid() -> str:
    return str(uuid.uuid4())


# --- Order aggregate ---


class Order(Base):
    """Root of the Order aggregate. State changes only through the methods below."""

    __tablename__ = "orders"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    consumer_id: Mapped[str] = mapped_column(String(36), index=True)
    restaurant_id: Mapped[str] = mapped_column(String(36))
    # Restaurant name at order time (snapshot); sent to Order History with OrderCreated.
    restaurant_name: Mapped[str] = mapped_column(String(255))
    state: Mapped[str] = mapped_column(String(32), default=OrderState.APPROVAL_PENDING)
    delivery_address: Mapped[str] = mapped_column(String(500))
    total: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    # Only the last 4 digits of the card are stored.
    card_last4: Mapped[str] = mapped_column(String(4))
    rejection_reason: Mapped[str | None] = mapped_column(String(64))
    # Reason of the last rejected cancellation (e.g. TICKET_ALREADY_ACCEPTED).
    cancel_rejection_reason: Mapped[str | None] = mapped_column(String(64))
    # Set when the restaurant declined the order (e.g. OUT_OF_STOCK).
    decline_reason: Mapped[str | None] = mapped_column(String(32))
    # Idempotency-Key sent by the client: a repeated request does not create a new order.
    idempotency_key: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    line_items: Mapped[list["OrderLineItem"]] = relationship(
        back_populates="order",
        cascade="all, delete-orphan",
        lazy="selectin",
        order_by="OrderLineItem.position",
    )

    __table_args__ = (
        UniqueConstraint("consumer_id", "idempotency_key", name="uq_orders_idempotency"),
    )

    @property
    def order_state(self) -> OrderState:
        return OrderState(self.state)

    def _apply(self, action: OrderAction) -> None:
        self.state = next_state(self.order_state, action)

    def approve(self) -> None:
        self._apply(OrderAction.APPROVE)

    def reject(self, reason: str) -> None:
        self._apply(OrderAction.REJECT)
        self.rejection_reason = reason

    def begin_cancel(self) -> None:
        self._apply(OrderAction.BEGIN_CANCEL)
        self.cancel_rejection_reason = None

    def begin_decline(self, reason: str) -> None:
        """The restaurant declined: lock the order like a cancellation and keep the reason."""
        self.begin_cancel()
        self.decline_reason = reason

    def confirm_cancel(self) -> None:
        self._apply(OrderAction.CONFIRM_CANCEL)

    def undo_cancel(self, reason: str | None = None) -> None:
        self._apply(OrderAction.UNDO_CANCEL)
        self.cancel_rejection_reason = reason


class OrderLineItem(Base):
    __tablename__ = "order_line_items"

    order_id: Mapped[str] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"), primary_key=True
    )
    # The same item is kept on one line (quantities merged).
    menu_item_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    position: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(255))
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    quantity: Mapped[int] = mapped_column(Integer)

    order: Mapped[Order] = relationship(back_populates="line_items")


# --- saga state ---


class SagaInstance(Base):
    """Persistent saga state: current step and expected reply (saga/framework.py)."""

    __tablename__ = "saga_instances"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)  # = saga_id in messages
    saga_type: Mapped[str] = mapped_column(String(32))
    order_id: Mapped[str] = mapped_column(String(36), index=True)
    step: Mapped[int] = mapped_column(Integer)
    compensating: Mapped[bool] = mapped_column(Boolean)
    state: Mapped[str] = mapped_column(String(16))
    expected_reply: Mapped[str | None] = mapped_column(String(64))
    failure_reason: Mapped[str | None] = mapped_column(String(64))
    # Deadline for the expected reply; after it SagaTimeoutWatcher takes over.
    deadline_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    timeouts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


# --- menu copy ---


class ReplicaRestaurant(Base):
    """Copy of Restaurant data; updated only from restaurant.events."""

    __tablename__ = "order_restaurants"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    minimum_order_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2))

    menu: Mapped[list["ReplicaMenuItem"]] = relationship(
        back_populates="restaurant", cascade="all, delete-orphan", lazy="selectin"
    )

    def to_domain(self) -> RestaurantMenu:
        return RestaurantMenu(
            id=self.id,
            name=self.name,
            minimum_order_amount=self.minimum_order_amount,
            items={m.id: MenuItemInfo(m.id, m.name, m.price) for m in self.menu},
        )


class ReplicaMenuItem(Base):
    __tablename__ = "order_menu_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    restaurant_id: Mapped[str] = mapped_column(
        ForeignKey("order_restaurants.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(255))
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))

    restaurant: Mapped[ReplicaRestaurant] = relationship(back_populates="menu")


__all__ = [
    "Base",
    "Order",
    "OrderLineItem",
    "OutboxMessage",
    "ProcessedMessage",
    "ReplicaMenuItem",
    "ReplicaRestaurant",
    "SagaInstance",
]
