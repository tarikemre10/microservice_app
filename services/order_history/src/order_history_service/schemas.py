from datetime import datetime
from typing import Any

from pydantic import BaseModel

from order_history_service.status import display_status


class LineItem(BaseModel):
    menu_item_id: str
    name: str
    price: str
    quantity: int


class TimelineEntry(BaseModel):
    type: str
    at: datetime


class StatusOut(BaseModel):
    code: str
    label: str


class OrderHistoryItem(BaseModel):
    order_id: str
    restaurant_id: str | None
    restaurant_name: str | None
    line_items: list[LineItem]
    total: str | None
    delivery_address: str | None
    status: StatusOut
    courier: str | None
    ready_by: str | None
    rejection_reason: str | None
    decline_reason: str | None
    created_at: datetime | None
    updated_at: datetime | None

    @classmethod
    def from_doc(cls, doc: dict[str, Any]) -> "OrderHistoryItem":
        return cls(**_fields(doc))


class OrderHistoryDetail(OrderHistoryItem):
    timeline: list[TimelineEntry]

    @classmethod
    def from_doc(cls, doc: dict[str, Any]) -> "OrderHistoryDetail":
        timeline = sorted(doc.get("timeline", []), key=lambda e: e["at"])
        return cls(**_fields(doc), timeline=[TimelineEntry(**e) for e in timeline])


def _fields(doc: dict[str, Any]) -> dict[str, Any]:
    shown = display_status(doc)
    return {
        "order_id": doc["_id"],
        "restaurant_id": doc.get("restaurantId"),
        "restaurant_name": doc.get("restaurantName"),
        "line_items": [
            LineItem(
                menu_item_id=li["menuItemId"],
                name=li["name"],
                price=li["price"],
                quantity=li["quantity"],
            )
            for li in doc.get("lineItems", [])
        ],
        "total": doc.get("total"),
        "delivery_address": doc.get("deliveryAddress"),
        "status": StatusOut(code=shown.code, label=shown.label),
        "courier": shown.courier,
        "ready_by": doc.get("readyBy"),
        "rejection_reason": doc.get("rejectionReason"),
        "decline_reason": doc.get("declineReason"),
        "created_at": doc.get("createdAt"),
        "updated_at": doc.get("updatedAt"),
    }
