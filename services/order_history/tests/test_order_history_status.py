"""Status shown to the customer (docs/messaging.md §7), unit tests without a DB."""

import pytest
from order_history_service.status import (
    EVENT_STAGES,
    DeliveryStage,
    OrderStage,
    TicketStage,
    display_status,
)


def view(*events: str, **extra) -> dict:
    """Mimics the ranks events write with `$max` (order does not matter)."""
    doc: dict = dict(extra)
    for event in events:
        field, stage = EVENT_STAGES[event]
        doc[field] = max(doc.get(field, 0), int(stage))
    return doc


@pytest.mark.parametrize(
    ("events", "code"),
    [
        (["OrderCreated"], "APPROVAL_PENDING"),
        (["OrderCreated", "OrderApproved"], "APPROVED"),
        (["OrderCreated", "OrderRejected"], "REJECTED"),
        (["OrderCreated", "OrderApproved", "OrderCancelled"], "CANCELLED"),
        (["OrderApproved", "TicketAccepted"], "ACCEPTED"),
        (["OrderApproved", "TicketAccepted", "TicketPreparationStarted"], "PREPARING"),
        (["OrderApproved", "TicketReadyForPickup"], "READY_FOR_PICKUP"),
        (["OrderApproved", "TicketReadyForPickup", "DeliveryPickedUp"], "PICKED_UP"),
        (["OrderApproved", "TicketReadyForPickup", "DeliveryDelivered"], "DELIVERED"),
    ],
)
def test_most_advanced_stage_is_shown(events, code) -> None:
    assert display_status(view(*events)).code == code


def test_courier_assignment_does_not_change_main_status() -> None:
    """CourierAssigned arriving before preparation does not move the status back."""
    early = view("OrderApproved", "TicketAccepted", "CourierAssigned", courierName="Ali")
    shown = display_status(early)
    assert (shown.code, shown.courier) == ("ACCEPTED", "Kurye: Ali")
    later = view("OrderApproved", "TicketAccepted", "CourierAssigned", "TicketPreparationStarted")
    assert display_status(later).code == "PREPARING"


def test_order_of_arrival_does_not_matter() -> None:
    events = ["OrderCreated", "OrderApproved", "TicketAccepted", "DeliveryScheduled"]
    assert display_status(view(*events)) == display_status(view(*reversed(events)))


@pytest.mark.parametrize(
    ("events", "courier"),
    [
        (["OrderApproved"], None),
        (["OrderApproved", "TicketAccepted", "DeliveryScheduled"], "Kurye bekleniyor"),
        (["OrderApproved", "DeliveryScheduled", "CourierAssigned"], "Kurye: Ali"),
        (["OrderApproved", "DeliveryDelivered"], "Kurye: Ali"),
    ],
)
def test_courier_field(events, courier) -> None:
    assert display_status(view(*events, courierName="Ali")).courier == courier


def test_labels_are_turkish() -> None:
    assert display_status(view("OrderCreated")).label == "Onay bekliyor"
    assert display_status(view("OrderApproved", "DeliveryPickedUp")).label == "Yolda"


def test_partial_view_before_order_created() -> None:
    # OrderCreated has not arrived yet, only a ticket event.
    assert display_status(view("TicketAccepted")).code == "ACCEPTED"
    assert display_status({}).code == "APPROVAL_PENDING"


def test_every_stage_has_a_label() -> None:
    from order_history_service.status import LABELS

    names = {s.name for e in (OrderStage, TicketStage) for s in e} | {
        DeliveryStage.PICKED_UP.name,
        DeliveryStage.DELIVERED.name,
    }
    assert names <= set(LABELS)


def test_restaurant_decline_has_its_own_status() -> None:
    declined = view("OrderCreated", "OrderApproved", "OrderCancelled", declineReason="TOO_BUSY")
    shown = display_status(declined)
    assert (shown.code, shown.label, shown.courier) == ("DECLINED", "Restoran reddetti", None)
