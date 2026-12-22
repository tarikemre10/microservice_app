"""Order status shown to the customer (docs/messaging.md §7). Pure Python, tested without a DB.

The read model stores the progress of three sources as rank numbers in separate fields
(`orderRank`, `ticketRank`, `deliveryRank`). Ranks only grow via `$max`, so an out-of-order or
late event from another topic cannot move the status back. The shown status is the furthest
stage reached; courier info progresses in parallel with preparation, so it is a separate field.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import IntEnum
from typing import Any


class OrderStage(IntEnum):
    APPROVAL_PENDING = 1  # OrderCreated
    APPROVED = 2
    REJECTED = 3  # only from APPROVAL_PENDING
    CANCELLED = 4  # only from APPROVED


class TicketStage(IntEnum):
    ACCEPTED = 1
    PREPARING = 2
    READY_FOR_PICKUP = 3


class DeliveryStage(IntEnum):
    SCHEDULED = 1
    COURIER_ASSIGNED = 2
    PICKED_UP = 3
    DELIVERED = 4


# Event -> which field reaches which stage.
EVENT_STAGES: Mapping[str, tuple[str, IntEnum]] = {
    "OrderCreated": ("orderRank", OrderStage.APPROVAL_PENDING),
    "OrderApproved": ("orderRank", OrderStage.APPROVED),
    "OrderRejected": ("orderRank", OrderStage.REJECTED),
    "OrderCancelled": ("orderRank", OrderStage.CANCELLED),
    "TicketAccepted": ("ticketRank", TicketStage.ACCEPTED),
    "TicketPreparationStarted": ("ticketRank", TicketStage.PREPARING),
    "TicketReadyForPickup": ("ticketRank", TicketStage.READY_FOR_PICKUP),
    "DeliveryScheduled": ("deliveryRank", DeliveryStage.SCHEDULED),
    "CourierAssigned": ("deliveryRank", DeliveryStage.COURIER_ASSIGNED),
    "DeliveryPickedUp": ("deliveryRank", DeliveryStage.PICKED_UP),
    "DeliveryDelivered": ("deliveryRank", DeliveryStage.DELIVERED),
    # The courier gave the delivery back: the rank goes down to SCHEDULED (see LOWERING_EVENTS).
    "CourierReleased": ("deliveryRank", DeliveryStage.SCHEDULED),
}

# Events that move a rank back with `$min` instead of `$max`. Safe only because all delivery events
# share one topic and key (orderId), so a release always arrives before the next assignment.
LOWERING_EVENTS = frozenset({"CourierReleased"})

LABELS: Mapping[str, str] = {
    "APPROVAL_PENDING": "Onay bekliyor",
    "APPROVED": "Restoranın onayı bekleniyor",
    "REJECTED": "Reddedildi",
    "CANCELLED": "İptal edildi",
    "DECLINED": "Restoran reddetti",
    "ACCEPTED": "Restoran kabul etti",
    "PREPARING": "Hazırlanıyor",
    "READY_FOR_PICKUP": "Hazır, kurye alacak",
    "PICKED_UP": "Yolda",
    "DELIVERED": "Teslim edildi",
}

# Stages of the main status in progress order (§7 table). Courier assignment is not included.
_PROGRESS = [
    "APPROVAL_PENDING",
    "APPROVED",
    "ACCEPTED",
    "PREPARING",
    "READY_FOR_PICKUP",
    "PICKED_UP",
    "DELIVERED",
]


@dataclass(frozen=True)
class DisplayStatus:
    code: str
    label: str
    courier: str | None  # "Kurye bekleniyor" / "Kurye: Ali" / None (no delivery)


def _stage(enum: type[IntEnum], rank: int | None) -> str | None:
    return enum(rank).name if rank else None


def display_status(view: Mapping[str, Any]) -> DisplayStatus:
    order = _stage(OrderStage, view.get("orderRank"))
    ticket = _stage(TicketStage, view.get("ticketRank"))
    delivery = _stage(DeliveryStage, view.get("deliveryRank"))

    if order == "CANCELLED" and view.get("declineReason"):
        code = "DECLINED"
    elif order in ("REJECTED", "CANCELLED"):
        code = order
    else:
        reached = [order, ticket]
        if delivery in ("PICKED_UP", "DELIVERED"):
            reached.append(delivery)
        # Progress is visible from other events even before OrderCreated arrives.
        code = max((s for s in reached if s), key=_PROGRESS.index, default="APPROVAL_PENDING")

    if delivery is None or order in ("REJECTED", "CANCELLED"):
        courier = None
    elif delivery == "SCHEDULED":
        courier = "Kurye bekleniyor"
    else:
        courier = f"Kurye: {view.get('courierName') or '-'}"
    return DisplayStatus(code=code, label=LABELS[code], courier=courier)
