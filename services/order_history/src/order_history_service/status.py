"""Müşterinin gördüğü sipariş durumu (docs/messaging.md §7). Saf Python, DB'siz test edilir.

Okuma modeli üç kaynağın ilerlemesini ayrı alanlarda **sıra numarası** olarak tutar
(`orderRank`, `ticketRank`, `deliveryRank`). Numaralar yalnızca `$max` ile artar: farklı
topic'lerden sırasız ya da geç gelen bir event durumu geri alamaz. Gösterilen durum, ulaşılan
en ileri aşamadır; kurye bilgisi hazırlıkla paralel ilerlediği için ayrı bir alandır.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import IntEnum
from typing import Any


class OrderStage(IntEnum):
    APPROVAL_PENDING = 1  # OrderCreated
    APPROVED = 2
    REJECTED = 3  # yalnızca APPROVAL_PENDING'den gelir
    CANCELLED = 4  # yalnızca APPROVED'dan gelir


class TicketStage(IntEnum):
    ACCEPTED = 1
    PREPARING = 2
    READY_FOR_PICKUP = 3


class DeliveryStage(IntEnum):
    SCHEDULED = 1
    COURIER_ASSIGNED = 2
    PICKED_UP = 3
    DELIVERED = 4


# Event → hangi alanın hangi aşamaya ulaştığı.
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
}

LABELS: Mapping[str, str] = {
    "APPROVAL_PENDING": "Onay bekliyor",
    "APPROVED": "Restoranın onayı bekleniyor",
    "REJECTED": "Reddedildi",
    "CANCELLED": "İptal edildi",
    "ACCEPTED": "Restoran kabul etti",
    "PREPARING": "Hazırlanıyor",
    "READY_FOR_PICKUP": "Hazır, kurye alacak",
    "PICKED_UP": "Yolda",
    "DELIVERED": "Teslim edildi",
}

# Ana duruma katkı veren aşamalar, ilerleme sırasıyla (§7 tablosu). Kurye ataması dahil değil.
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
    courier: str | None  # "Kurye bekleniyor" / "Kurye: Ali" / None (teslimat yok)


def _stage(enum: type[IntEnum], rank: int | None) -> str | None:
    return enum(rank).name if rank else None


def display_status(view: Mapping[str, Any]) -> DisplayStatus:
    order = _stage(OrderStage, view.get("orderRank"))
    ticket = _stage(TicketStage, view.get("ticketRank"))
    delivery = _stage(DeliveryStage, view.get("deliveryRank"))

    if order in ("REJECTED", "CANCELLED"):
        code = order
    else:
        reached = [order, ticket]
        if delivery in ("PICKED_UP", "DELIVERED"):
            reached.append(delivery)
        # OrderCreated henüz gelmemiş olsa da diğer event'lerden ilerleme görünür.
        code = max((s for s in reached if s), key=_PROGRESS.index, default="APPROVAL_PENDING")

    if delivery is None or order in ("REJECTED", "CANCELLED"):
        courier = None
    elif delivery == "SCHEDULED":
        courier = "Kurye bekleniyor"
    else:
        courier = f"Kurye: {view.get('courierName') or '-'}"
    return DisplayStatus(code=code, label=LABELS[code], courier=courier)
