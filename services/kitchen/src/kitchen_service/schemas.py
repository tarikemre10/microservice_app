from datetime import UTC, datetime, timedelta

from pydantic import AwareDatetime, BaseModel, field_validator

from kitchen_service.domain import DeclineReason, TicketState
from kitchen_service.models import Ticket

MAX_READY_AHEAD = timedelta(hours=24)


class AcceptIn(BaseModel):
    # Absolute time with time zone (e.g. "2026-12-22T19:30:00+03:00"); must be in the future.
    ready_by: AwareDatetime

    @field_validator("ready_by")
    @classmethod
    def _in_future(cls, value: datetime) -> datetime:
        now = datetime.now(UTC)
        if value <= now:
            raise ValueError("Hazır olma saati gelecekte olmalıdır.")
        if value > now + MAX_READY_AHEAD:
            raise ValueError("Hazır olma saati en fazla 24 saat sonrası olabilir.")
        return value


class DeclineIn(BaseModel):
    reason: DeclineReason


class TicketLineItemOut(BaseModel):
    menu_item_id: str
    name: str
    quantity: int


class TicketOut(BaseModel):
    id: str
    order_id: str
    restaurant_id: str
    state: TicketState
    ready_by: datetime | None
    accepted_at: datetime | None
    decline_reason: DeclineReason | None
    line_items: list[TicketLineItemOut]
    created_at: datetime

    @classmethod
    def from_model(cls, ticket: Ticket) -> "TicketOut":
        return cls(
            id=ticket.id,
            order_id=ticket.id,
            restaurant_id=ticket.restaurant_id,
            state=ticket.ticket_state,
            ready_by=ticket.ready_by,
            accepted_at=ticket.accepted_at,
            decline_reason=ticket.decline_reason,
            line_items=[
                TicketLineItemOut(menu_item_id=li.menu_item_id, name=li.name, quantity=li.quantity)
                for li in ticket.line_items
            ],
            created_at=ticket.created_at,
        )
