"""Order flows on the real stack: sagas, compensation, semantic lock, CQRS, authorization,
restaurant decline and courier release."""

from __future__ import annotations

import uuid
from decimal import Decimal

from support import (
    DECLINED_CARD,
    Api,
    accept,
    eventually,
    finish_delivery,
    history,
    order_state,
    place_order,
    ready_by,
    register_and_login,
    ticket,
)

TIMELINE_HAPPY = [
    "OrderCreated",
    "OrderApproved",
    "TicketAccepted",
    "DeliveryScheduled",
    "CourierAssigned",
    "TicketPreparationStarted",
    "TicketReadyForPickup",
    "DeliveryPickedUp",
    "DeliveryDelivered",
]


def test_happy_path_order_is_delivered(customer, owner, courier, restaurant):
    response = place_order(customer, restaurant, {"Mercimek Çorbası": 2, "Ayran": 1})
    assert response.status_code == 201, response.text
    order = response.json()
    order_id = order["id"]
    assert order["total"] == "140.00"
    assert order["card_last4"] == "1111"

    order_state(customer, order_id, "APPROVED")
    payment = customer.api.ok("GET", f"/accounting/payments/{order_id}")
    assert payment["state"] == "AUTHORIZED"
    assert Decimal(payment["amount"]) == Decimal("140.00")
    history(customer, order_id, "APPROVED")

    accepted = accept(owner, order_id)
    assert accepted["state"] == "ACCEPTED"
    # The delivery is created when the restaurant accepts and goes to the available courier idle the
    # longest. Seed couriers are on a break; if another courier was made available manually, it gets
    # the delivery.
    assigned = eventually(
        lambda: (
            (c := customer.api.ok("GET", f"/order-history/{order_id}")["courier"])
            and c != "Kurye bekleniyor"
            and c
        ),
        what="teslimata kurye atandı",
    )
    assert assigned == f"Kurye: {courier.name}", (
        f"Teslimat testin kuryesine değil '{assigned}' kuryesine gitti: yığında müsait başka "
        "bir kurye var. Temiz yığın için: make clean && make up"
    )
    delivery = courier.api.ok("GET", "/delivery/couriers/me")["current_delivery"]
    assert delivery["order_id"] == order_id
    assert delivery["restaurant_name"] == restaurant["name"]

    # The courier cannot pick up before the restaurant marks it ready.
    early = courier.api.post(f"/delivery/deliveries/{order_id}/pickup")
    assert early.status_code == 409, early.text

    owner.api.ok("POST", f"/kitchen/tickets/{order_id}/preparing")
    owner.api.ok("POST", f"/kitchen/tickets/{order_id}/ready")
    eventually(
        lambda: (
            courier.api.ok("GET", "/delivery/couriers/me")["current_delivery"]["ready_for_pickup"]
            or None
        ),
        what="teslimat alınmaya hazır",
    )
    picked = courier.api.ok("POST", f"/delivery/deliveries/{order_id}/pickup")
    assert picked["state"] == "PICKED_UP"
    history(customer, order_id, "PICKED_UP")
    delivered = courier.api.ok("POST", f"/delivery/deliveries/{order_id}/deliver")
    assert delivered["state"] == "DELIVERED"

    doc = history(customer, order_id, "DELIVERED")
    assert doc["courier"] == f"Kurye: {courier.name}"
    assert [e["type"] for e in doc["timeline"]] == TIMELINE_HAPPY
    assert eventually(lambda: ticket(owner, order_id, "PICKED_UP"), what="ticket PICKED_UP")
    assert courier.api.ok("GET", "/delivery/couriers/me")["current_delivery"] is None


def test_declined_card_is_compensated(customer, owner, restaurant):
    response = place_order(customer, restaurant, {"Pilav": 2}, card=DECLINED_CARD)
    assert response.status_code == 201, response.text
    order_id = response.json()["id"]

    order = order_state(customer, order_id, "REJECTED")
    assert order["rejection_reason"] == "CARD_DECLINED"
    payment = customer.api.ok("GET", f"/accounting/payments/{order_id}")
    assert payment["state"] == "DECLINED"
    doc = history(customer, order_id, "REJECTED")
    assert doc["rejection_reason"] == "CARD_DECLINED"
    # Compensation: ticket CREATE_REJECTED, never shown to the restaurant.
    assert ticket(owner, order_id) is None
    assert ticket(owner, order_id, "CANCELLED", "PICKED_UP") is None


def test_cancel_before_acceptance(customer, owner, restaurant):
    order_id = place_order(customer, restaurant, {"Pilav": 1, "Ayran": 1}).json()["id"]
    order_state(customer, order_id, "APPROVED")
    eventually(lambda: ticket(owner, order_id, "AWAITING_ACCEPTANCE"), what="ticket görünür")

    cancelled = customer.api.ok("POST", f"/orders/{order_id}/cancel")
    assert cancelled["state"] == "CANCEL_PENDING"
    order_state(customer, order_id, "CANCELLED")
    assert customer.api.ok("GET", f"/accounting/payments/{order_id}")["state"] == "REVERSED"
    assert eventually(lambda: ticket(owner, order_id, "CANCELLED"), what="ticket iptal")
    assert ticket(owner, order_id) is None  # removed from the active list
    history(customer, order_id, "CANCELLED")

    again = customer.api.post(f"/orders/{order_id}/cancel")
    assert again.status_code == 409


def test_late_cancel_is_rejected(customer, owner, courier, restaurant):
    order_id = place_order(customer, restaurant, {"Mercimek Çorbası": 1}).json()["id"]
    order_state(customer, order_id, "APPROVED")
    accept(owner, order_id)

    customer.api.ok("POST", f"/orders/{order_id}/cancel")
    order = eventually(
        lambda: (
            (o := customer.api.ok("GET", f"/orders/{order_id}"))["cancel_rejection_reason"] and o
        ),
        what="iptal reddedildi",
    )
    assert order["state"] == "APPROVED"
    assert order["cancel_rejection_reason"] == "TICKET_ALREADY_ACCEPTED"
    assert customer.api.ok("GET", f"/accounting/payments/{order_id}")["state"] == "AUTHORIZED"
    assert ticket(owner, order_id)["state"] == "ACCEPTED"
    finish_delivery(owner, courier, order_id)


def test_cancel_racing_acceptance_ends_consistent(customer, owner, courier, restaurant):
    """Semantic lock: cannot accept while cancelling; whichever comes first wins."""
    order_id = place_order(customer, restaurant, {"Ayran": 3}).json()["id"]
    order_state(customer, order_id, "APPROVED")
    eventually(lambda: ticket(owner, order_id, "AWAITING_ACCEPTANCE"), what="ticket görünür")

    customer.api.ok("POST", f"/orders/{order_id}/cancel")
    accept_response = owner.api.post(
        f"/kitchen/tickets/{order_id}/accept", json={"ready_by": ready_by()}
    )
    final = order_state(customer, order_id, "CANCELLED", "APPROVED")
    if accept_response.status_code == 200:
        # The accept was processed before the cancel: the cancel is rejected and the order
        # continues.
        final = eventually(
            lambda: (
                (o := customer.api.ok("GET", f"/orders/{order_id}"))["cancel_rejection_reason"]
                and o
            ),
            what="iptal reddi",
        )
        assert final["state"] == "APPROVED"
        finish_delivery(owner, courier, order_id)
    else:
        # Ticket CANCEL_PENDING (locked) or already CANCELLED: accept gets 409, the cancel
        # completes.
        assert accept_response.status_code == 409, accept_response.text
        assert order_state(customer, order_id, "CANCELLED")["state"] == "CANCELLED"


def test_idempotency_key_returns_same_order(customer, owner, restaurant):
    key = str(uuid.uuid4())
    first = place_order(customer, restaurant, {"Pilav": 3}, key=key)
    second = place_order(customer, restaurant, {"Pilav": 3}, key=key)
    assert first.status_code == 201
    assert second.status_code in (200, 201)
    assert second.json()["id"] == first.json()["id"]
    order_id = first.json()["id"]
    order_state(customer, order_id, "APPROVED")
    tickets = owner.api.ok("GET", "/kitchen/tickets")
    assert sum(t["order_id"] == order_id for t in tickets) == 1


def test_minimum_order_amount(customer, restaurant):
    response = place_order(customer, restaurant, {"Ayran": 1})  # 20 < 50
    assert response.status_code == 422
    assert "Minimum" in response.text or "minimum" in response.text


def test_menu_revision_reaches_order_service(customer, owner, restaurant):
    menu = [
        {"id": m["id"], "name": m["name"], "price": "55.00" if m["name"] == "Pilav" else m["price"]}
        for m in restaurant["menu"]
    ]
    try:
        owner.api.ok("PUT", f"/restaurants/{restaurant['id']}/menu", json={"menu": menu})

        def priced() -> str | None:
            response = place_order(customer, restaurant, {"Pilav": 1}, key=str(uuid.uuid4()))
            assert response.status_code == 201, response.text
            total = response.json()["total"]
            return total if total == "55.00" else None

        # There may be intermediate orders with the old price (the copy lags by a few hundred ms).
        assert eventually(priced, timeout=15, what="yeni fiyat Order'da") == "55.00"
    finally:
        original = [
            {"id": m["id"], "name": m["name"], "price": m["price"]} for m in restaurant["menu"]
        ]
        owner.api.ok("PUT", f"/restaurants/{restaurant['id']}/menu", json={"menu": original})


def test_authorization(customer, other_customer, owner, restaurant):
    anon = Api()
    assert anon.get("/orders/whatever").status_code == 401
    assert anon.get("/order-history").status_code == 401
    assert customer.api.get("/kitchen/tickets").status_code == 403
    assert owner.api.post("/orders", json={}).status_code in (403, 422)

    order_id = place_order(customer, restaurant, {"Pilav": 2}).json()["id"]
    assert other_customer.api.get(f"/orders/{order_id}").status_code == 404
    assert other_customer.api.post(f"/orders/{order_id}/cancel").status_code == 404

    # Identity headers sent by the client are stripped at the gateway.
    spoofed = anon.get("/kitchen/tickets", headers={"X-User-Id": "x", "X-User-Role": "restaurant"})
    assert spoofed.status_code == 401
    forged = customer.api.get("/kitchen/tickets", headers={"X-User-Role": "restaurant"})
    assert forged.status_code == 403


def test_order_history_lists_newest_first(customer, restaurant):
    order_id = place_order(customer, restaurant, {"Mercimek Çorbası": 1}).json()["id"]

    def listed() -> list[dict] | None:
        items = customer.api.ok("GET", "/order-history", params={"limit": 50})
        return items if items and items[0]["order_id"] == order_id else None

    items = eventually(listed, what="yeni sipariş listenin başında")
    created = [i["created_at"] for i in items]
    assert created == sorted(created, reverse=True)
    assert {i["restaurant_name"] for i in items} == {restaurant["name"]}


def test_restaurant_decline_cancels_and_refunds(customer, owner, restaurant):
    order_id = place_order(customer, restaurant, {"Pilav": 2}).json()["id"]
    order_state(customer, order_id, "APPROVED")
    eventually(lambda: ticket(owner, order_id, "AWAITING_ACCEPTANCE"), what="ticket görünür")

    declined = owner.api.ok(
        "POST", f"/kitchen/tickets/{order_id}/decline", json={"reason": "OUT_OF_STOCK"}
    )
    assert declined["state"] == "DECLINED"
    # Decline Order Saga: the payment is reversed and the order cancelled with the reason.
    order = order_state(customer, order_id, "CANCELLED")
    assert order["decline_reason"] == "OUT_OF_STOCK"
    assert customer.api.ok("GET", f"/accounting/payments/{order_id}")["state"] == "REVERSED"
    doc = history(customer, order_id, "DECLINED")
    assert (doc["status"]["label"], doc["decline_reason"]) == ("Restoran reddetti", "OUT_OF_STOCK")
    assert ticket(owner, order_id) is None
    assert ticket(owner, order_id, "DECLINED")["decline_reason"] == "OUT_OF_STOCK"
    # The order is closed: neither cancel nor accept is possible any more.
    assert customer.api.post(f"/orders/{order_id}/cancel").status_code == 409
    late = owner.api.post(f"/kitchen/tickets/{order_id}/accept", json={"ready_by": ready_by()})
    assert late.status_code == 409


def test_courier_release_reassigns_delivery(customer, owner, courier, restaurant, suffix):
    second = register_and_login("courier", f"E2E Kurye 2 {suffix}", f"{suffix}k2")
    eventually(
        lambda: second.api.get("/delivery/couriers/me").status_code == 200 or None,
        what="ikinci kurye profili oluştu",
    )
    order_id = place_order(customer, restaurant, {"Mercimek Çorbası": 1}).json()["id"]
    order_state(customer, order_id, "APPROVED")
    accept(owner, order_id)
    # The test courier has been idle the longest, so the delivery goes to them first.
    eventually(
        lambda: (
            (d := courier.api.ok("GET", "/delivery/couriers/me")["current_delivery"])
            and d["order_id"] == order_id
            and d
        ),
        what="teslimat testin kuryesinde",
    )
    second.api.ok("PUT", "/delivery/couriers/me/availability", json={"available": True})
    try:
        released = courier.api.ok("POST", f"/delivery/deliveries/{order_id}/release")
        assert (released["available"], released["current_delivery"]) == (False, None)
        eventually(
            lambda: (
                customer.api.ok("GET", f"/order-history/{order_id}")["courier"]
                == f"Kurye: {second.name}"
                or None
            ),
            what="teslimat ikinci kuryeye geçti",
        )
        doc = customer.api.ok("GET", f"/order-history/{order_id}")
        assert "CourierReleased" in [e["type"] for e in doc["timeline"]]
        finish_delivery(owner, second, order_id)
    finally:
        second.api.put("/delivery/couriers/me/availability", json={"available": False})
        courier.api.put("/delivery/couriers/me/availability", json={"available": True})
