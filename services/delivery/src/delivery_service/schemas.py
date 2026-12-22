"""Delivery servisinin HTTP şemaları (istek/cevap modelleri) ve ORM → cevap dönüşümü."""

from datetime import datetime

from pydantic import BaseModel

from delivery_service.domain import DeliveryState
from delivery_service.models import Courier, Delivery


class AvailabilityIn(BaseModel):
    available: bool


class DeliveryOut(BaseModel):
    id: str
    order_id: str
    state: DeliveryState
    restaurant_name: str | None
    pickup_address: str | None
    delivery_address: str | None
    ready_by: datetime | None
    ready_for_pickup: bool
    assigned_at: datetime | None
    picked_up_at: datetime | None
    delivered_at: datetime | None

    @classmethod
    def from_model(cls, d: Delivery) -> "DeliveryOut":
        return cls(
            id=d.id,
            order_id=d.id,
            state=d.delivery_state,
            restaurant_name=d.restaurant_name,
            pickup_address=d.pickup_address,
            delivery_address=d.delivery_address,
            ready_by=d.ready_by,
            ready_for_pickup=d.ready_for_pickup,
            assigned_at=d.assigned_at,
            picked_up_at=d.picked_up_at,
            delivered_at=d.delivered_at,
        )


class CourierOut(BaseModel):
    id: str
    name: str
    available: bool
    current_delivery: DeliveryOut | None

    @classmethod
    def from_model(cls, courier: Courier, current: Delivery | None) -> "CourierOut":
        return cls(
            id=courier.id,
            name=courier.name,
            available=courier.available,
            current_delivery=DeliveryOut.from_model(current) if current else None,
        )
