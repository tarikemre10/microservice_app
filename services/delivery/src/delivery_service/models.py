"""Delivery servisinin veritabanı modelleri: kurye, teslimat ve diğer servislerden kopyalar."""

from datetime import UTC, datetime

from fd_common import Base
from fd_common.messaging import OutboxMessage, ProcessedMessage  # metadata'ya kaydolsunlar
from sqlalchemy import Boolean, DateTime, String, false, func
from sqlalchemy.orm import Mapped, mapped_column

from delivery_service.domain import DeliveryAction, DeliveryState, apply, check_pickup


class Courier(Base):
    """Kurye profili. id, auth servisindeki kullanıcının id'sidir (UserRegistered ile gelir)."""

    __tablename__ = "couriers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    # Kurye yeni teslimat almak istiyor mu? Elindeki teslimat bundan etkilenmez.
    available: Mapped[bool] = mapped_column(Boolean, server_default=false(), default=False)
    # Bir kurye aynı anda tek teslimat taşır; boşsa NULL.
    current_delivery_id: Mapped[str | None] = mapped_column(String(36))
    # Müsait ve boş olduğu andan beri geçen süre: atamada en uzun bekleyen önce seçilir.
    idle_since: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    @property
    def is_free(self) -> bool:
        return self.available and self.current_delivery_id is None


class Delivery(Base):
    """Teslimat aggregate'i. id = siparişin id'si (Kitchen'daki ticket gibi, K84)."""

    __tablename__ = "deliveries"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    restaurant_id: Mapped[str] = mapped_column(String(36))
    restaurant_name: Mapped[str | None] = mapped_column(String(255))
    pickup_address: Mapped[str | None] = mapped_column(String(500))
    delivery_address: Mapped[str | None] = mapped_column(String(500))
    ready_by: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ready_for_pickup: Mapped[bool] = mapped_column(Boolean, default=False)
    state: Mapped[str] = mapped_column(String(32), index=True)
    courier_id: Mapped[str | None] = mapped_column(String(36), index=True)
    assigned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    picked_up_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    @property
    def delivery_state(self) -> DeliveryState:
        return DeliveryState(self.state)

    def _apply(self, action: DeliveryAction) -> bool:
        new_state, changed = apply(self.delivery_state, action)
        self.state = new_state
        return changed

    def assign(self, courier: Courier) -> None:
        self._apply(DeliveryAction.ASSIGN)
        self.courier_id = courier.id
        self.assigned_at = datetime.now(UTC)

    def pick_up(self) -> bool:
        check_pickup(self.delivery_state, self.ready_for_pickup)
        changed = self._apply(DeliveryAction.PICK_UP)
        if changed:
            self.picked_up_at = datetime.now(UTC)
        return changed

    def deliver(self) -> bool:
        changed = self._apply(DeliveryAction.DELIVER)
        if changed:
            self.delivered_at = datetime.now(UTC)
        return changed


class DeliveryRestaurant(Base):
    """Restoran adı ve adresi kopyası (RestaurantCreated): kuryenin alım adresi."""

    __tablename__ = "delivery_restaurants"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    address: Mapped[str] = mapped_column(String(500))


class DeliveryOrderAddress(Base):
    """Siparişin teslimat adresi kopyası (OrderCreated)."""

    __tablename__ = "delivery_order_addresses"

    order_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    delivery_address: Mapped[str] = mapped_column(String(500))


__all__ = [
    "Base",
    "Courier",
    "Delivery",
    "DeliveryOrderAddress",
    "DeliveryRestaurant",
    "OutboxMessage",
    "ProcessedMessage",
]
