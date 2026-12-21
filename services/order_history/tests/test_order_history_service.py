"""Order History: projeksiyon (gerçek MongoDB) ve müşteri API'si."""

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fd_common import create_app
from fd_common.context import set_service_name
from fd_common.messaging import Envelope, MessageKind
from fd_common.testing import as_user, mongo_url, requires_mongo
from httpx import ASGITransport, AsyncClient
from order_history_service.api import router
from order_history_service.config import Settings
from order_history_service.mongo import prepare
from order_history_service.projections import consumer
from pymongo import AsyncMongoClient
from pymongo.asynchronous.collection import AsyncCollection

pytestmark = requires_mongo
BASE = "/api/order-history"
CUSTOMER = as_user("c-1", "customer")
T0 = datetime(2026, 12, 21, 12, 0, tzinfo=UTC)


@pytest.fixture
async def ctx() -> AsyncIterator[tuple[AsyncClient, AsyncCollection]]:
    set_service_name("order-history")
    mongo: AsyncMongoClient = AsyncMongoClient(mongo_url(), tz_aware=True)
    name = f"test_{uuid.uuid4().hex[:12]}"
    try:
        orders = await prepare(mongo[name])
        consumer.attach(orders)
        app = create_app(Settings(KAFKA_BOOTSTRAP_SERVERS=None), routers=[router])
        app.state.orders = orders
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            yield client, orders
    finally:
        await mongo.drop_database(name)
        await mongo.close()


def event(type: str, order_id: str = "o-1", minute: int = 0, **payload: Any) -> Envelope:
    return Envelope(
        type=type,
        kind=MessageKind.EVENT,
        source="test",
        occurred_at=T0 + timedelta(minutes=minute),
        payload={"orderId": order_id, **payload},
    )


def order_created(order_id: str = "o-1", consumer_id: str = "c-1", minute: int = 0) -> Envelope:
    return event(
        "OrderCreated",
        order_id,
        minute,
        consumerId=consumer_id,
        restaurantId="r-1",
        restaurantName="Lezzet Durağı",
        lineItems=[{"menuItemId": "m-1", "name": "Lahmacun", "price": "90.50", "quantity": 2}],
        total="181.00",
        deliveryAddress="Yıldız Kampüsü",
    )


async def detail(client: AsyncClient, order_id: str = "o-1", headers=CUSTOMER) -> dict:
    response = await client.get(f"{BASE}/{order_id}", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


# --------------------------------------------------------------------------- projeksiyon


async def test_full_lifecycle(ctx) -> None:
    client, _ = ctx
    ready_by = (T0 + timedelta(minutes=30)).isoformat()
    steps = [
        (order_created(), "APPROVAL_PENDING", None),
        (event("OrderApproved", minute=1), "APPROVED", None),
        (
            event("TicketAccepted", minute=2, restaurantId="r-1", readyBy=ready_by),
            "ACCEPTED",
            None,
        ),
        (event("DeliveryScheduled", minute=2, deliveryId="o-1"), "ACCEPTED", "Kurye bekleniyor"),
        (event("CourierAssigned", minute=3, courierName="Ali"), "ACCEPTED", "Kurye: Ali"),
        (event("TicketPreparationStarted", minute=4), "PREPARING", "Kurye: Ali"),
        (event("TicketReadyForPickup", minute=5), "READY_FOR_PICKUP", "Kurye: Ali"),
        (event("DeliveryPickedUp", minute=6), "PICKED_UP", "Kurye: Ali"),
        (event("DeliveryDelivered", minute=7), "DELIVERED", "Kurye: Ali"),
    ]
    for envelope, code, courier in steps:
        assert await consumer.handle(envelope)
        body = await detail(client)
        assert (body["status"]["code"], body["courier"]) == (code, courier), envelope.type
    assert body["status"]["label"] == "Teslim edildi"
    assert body["ready_by"] == ready_by
    assert body["total"] == "181.00"
    assert body["line_items"][0]["name"] == "Lahmacun"
    assert [e["type"] for e in body["timeline"]] == [e.type for e, _, _ in steps]
    assert datetime.fromisoformat(body["created_at"]) == T0
    assert datetime.fromisoformat(body["updated_at"]) == T0 + timedelta(minutes=7)


async def test_duplicate_event_is_ignored(ctx) -> None:
    client, orders = ctx
    created = order_created()
    assert await consumer.handle(created)
    assert not await consumer.handle(created)  # aynı message_id
    approved = event("OrderApproved", minute=1)
    assert await consumer.handle(approved)
    assert not await consumer.handle(approved)
    doc = await orders.find_one({"_id": "o-1"})
    assert len(doc["timeline"]) == 2
    assert len(doc["applied"]) == 2


async def test_out_of_order_events_do_not_regress(ctx) -> None:
    """CourierAssigned hazırlıktan önce, geç gelen eski bir event durumu geri almaz."""
    client, _ = ctx
    for envelope in [
        order_created(),
        event("OrderApproved", minute=1),
        event("TicketAccepted", minute=2, readyBy=None),
        event("CourierAssigned", minute=3, courierName="Ali"),
        event("TicketReadyForPickup", minute=5),
        event("TicketPreparationStarted", minute=4),  # geç geldi
    ]:
        await consumer.handle(envelope)
    body = await detail(client)
    assert (body["status"]["code"], body["courier"]) == ("READY_FOR_PICKUP", "Kurye: Ali")


async def test_event_before_order_created_builds_partial_document(ctx) -> None:
    client, orders = ctx
    await consumer.handle(event("TicketAccepted", minute=2, readyBy=None))
    # consumerId henüz yok: müşterinin listesinde görünmez, detayı da 404.
    assert (await client.get(BASE, headers=CUSTOMER)).json() == []
    assert (await client.get(f"{BASE}/o-1", headers=CUSTOMER)).status_code == 404
    await consumer.handle(order_created())
    body = await detail(client)
    assert body["status"]["code"] == "ACCEPTED"
    assert body["restaurant_name"] == "Lezzet Durağı"


async def test_rejected_and_cancelled(ctx) -> None:
    client, _ = ctx
    await consumer.handle(order_created("o-1"))
    await consumer.handle(event("OrderRejected", "o-1", 1, reason="CARD_DECLINED"))
    await consumer.handle(order_created("o-2", minute=2))
    await consumer.handle(event("OrderApproved", "o-2", 3))
    await consumer.handle(event("OrderCancelled", "o-2", 4))
    rejected = await detail(client, "o-1")
    assert (rejected["status"]["code"], rejected["rejection_reason"]) == (
        "REJECTED",
        "CARD_DECLINED",
    )
    assert (await detail(client, "o-2"))["status"]["label"] == "İptal edildi"


# --------------------------------------------------------------------------- API


async def test_list_is_per_customer_newest_first_and_paginated(ctx) -> None:
    client, _ = ctx
    for i in range(5):
        await consumer.handle(order_created(f"o-{i}", minute=i))
    await consumer.handle(order_created("other", consumer_id="c-2", minute=10))

    listed = (await client.get(BASE, headers=CUSTOMER)).json()
    assert [o["order_id"] for o in listed] == ["o-4", "o-3", "o-2", "o-1", "o-0"]
    assert "timeline" not in listed[0]
    page = await client.get(BASE, params={"limit": 2, "offset": 2}, headers=CUSTOMER)
    assert [o["order_id"] for o in page.json()] == ["o-2", "o-1"]
    assert (await client.get(BASE, params={"limit": 0}, headers=CUSTOMER)).status_code == 422


async def test_access_control(ctx) -> None:
    client, _ = ctx
    await consumer.handle(order_created())
    assert (await client.get(BASE)).status_code == 401
    restaurant_user = as_user("owner-1", "restaurant")
    assert (await client.get(BASE, headers=restaurant_user)).status_code == 403
    other = as_user("c-2", "customer")
    assert (await client.get(f"{BASE}/o-1", headers=other)).status_code == 404
    assert (await client.get(f"{BASE}/missing", headers=CUSTOMER)).status_code == 404
