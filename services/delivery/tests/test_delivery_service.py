"""Delivery: replicas, opening deliveries, courier assignment and courier API (real Postgres)."""

import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from delivery_service.api import router
from delivery_service.config import Settings
from delivery_service.handlers import consumer
from delivery_service.models import Base, Courier, Delivery
from fd_common import create_app
from fd_common.context import set_service_name
from fd_common.db import Database
from fd_common.messaging import Envelope, MessageKind, OutboxMessage
from fd_common.testing import api_client, as_user, requires_postgres
from httpx import AsyncClient
from sqlalchemy import select, update

pytestmark = requires_postgres
BASE = "/api/delivery"
READY_BY = (datetime.now(UTC) + timedelta(minutes=30)).isoformat()


@pytest.fixture
async def ctx() -> AsyncIterator[tuple[AsyncClient, Database]]:
    set_service_name("delivery")
    app = create_app(Settings(DATABASE_URL=None, KAFKA_BOOTSTRAP_SERVERS=None), routers=[router])
    async with api_client(app, Base.metadata) as (client, db):
        consumer.attach_db(db)
        await handle(
            "RestaurantCreated",
            restaurantId="r-1",
            ownerUserId="owner-1",
            name="Lezzet Durağı",
            address="Davutpaşa Cd. No:1",
            minimumOrderAmount="0",
            menu=[],
        )
        yield client, db


# --- helpers ---


async def handle(type: str, **payload: Any) -> bool:
    return await consumer.handle(
        Envelope(type=type, kind=MessageKind.EVENT, source="test", payload=payload)
    )


async def register_courier(courier_id: str, name: str | None = None, role: str = "courier"):
    await handle(
        "UserRegistered", userId=courier_id, role=role, name=name or courier_id, email="k@x.com"
    )


async def order_created(order_id: str) -> None:
    await handle("OrderCreated", orderId=order_id, deliveryAddress=f"{order_id} adresi")


async def ticket_accepted(order_id: str) -> None:
    await handle("TicketAccepted", orderId=order_id, restaurantId="r-1", readyBy=READY_BY)


async def new_delivery(order_id: str) -> None:
    await order_created(order_id)
    await ticket_accepted(order_id)


def courier(courier_id: str) -> dict[str, str]:
    return as_user(courier_id, "courier")


async def set_available(client: AsyncClient, courier_id: str, available: bool = True) -> dict:
    response = await client.put(
        f"{BASE}/couriers/me/availability",
        json={"available": available},
        headers=courier(courier_id),
    )
    assert response.status_code == 200, response.text
    return response.json()


async def get_delivery(db: Database, order_id: str) -> Delivery:
    async with db.session_factory() as session:
        delivery = await session.get(Delivery, order_id)
        assert delivery is not None
        return delivery


async def events(db: Database) -> list[Envelope]:
    async with db.session_factory() as session:
        rows = await session.scalars(select(OutboxMessage).order_by(OutboxMessage.id))
        return [Envelope.model_validate(r.value) for r in rows]


async def event_types(db: Database) -> list[str]:
    return [e.type for e in await events(db)]


# --- replicas and opening ---


async def test_courier_profile_only_for_couriers(ctx) -> None:
    client, db = ctx
    await register_courier("k-1", "Ali")
    await register_courier("k-1", "Ali")  # repeat
    await register_courier("c-1", role="customer")
    async with db.session_factory() as session:
        couriers = (await session.scalars(select(Courier))).all()
    assert [(c.id, c.name, c.available) for c in couriers] == [("k-1", "Ali", False)]
    response = await client.get(f"{BASE}/couriers/me", headers=courier("k-1"))
    assert response.json() == {
        "id": "k-1",
        "name": "Ali",
        "available": False,
        "current_delivery": None,
    }


async def test_ticket_accepted_schedules_delivery_once(ctx) -> None:
    _, db = ctx
    await new_delivery("o-1")
    await ticket_accepted("o-1")  # repeated event (another message_id)
    delivery = await get_delivery(db, "o-1")
    assert delivery.state == "WAITING_FOR_COURIER"
    assert (delivery.restaurant_name, delivery.pickup_address, delivery.delivery_address) == (
        "Lezzet Durağı",
        "Davutpaşa Cd. No:1",
        "o-1 adresi",
    )
    assert await event_types(db) == ["DeliveryScheduled"]
    assert (await events(db))[0].payload == {
        "deliveryId": "o-1",
        "orderId": "o-1",
        "restaurantId": "r-1",
    }


async def test_address_filled_when_order_created_arrives_late(ctx) -> None:
    _, db = ctx
    await ticket_accepted("o-1")
    assert (await get_delivery(db, "o-1")).delivery_address is None
    await order_created("o-1")
    assert (await get_delivery(db, "o-1")).delivery_address == "o-1 adresi"


async def test_pickup_info_filled_when_restaurant_created_arrives_late(ctx) -> None:
    _, db = ctx
    await order_created("o-2")
    await handle("TicketAccepted", orderId="o-2", restaurantId="r-2", readyBy=READY_BY)
    delivery = await get_delivery(db, "o-2")
    assert (delivery.restaurant_name, delivery.pickup_address) == (None, None)
    restaurant = {"restaurantId": "r-2", "ownerUserId": "owner-2", "minimumOrderAmount": "0"}
    await handle("RestaurantCreated", **restaurant, name="Geç Gelen", address="Barbaros Blv. 5")
    delivery = await get_delivery(db, "o-2")
    assert (delivery.restaurant_name, delivery.pickup_address) == ("Geç Gelen", "Barbaros Blv. 5")
    # Another restaurant's delivery is not touched.
    await new_delivery("o-1")
    assert (await get_delivery(db, "o-1")).pickup_address == "Davutpaşa Cd. No:1"


# --- courier assignment ---


async def test_delivery_waits_until_courier_becomes_available(ctx) -> None:
    """No available courier: the delivery waits and is assigned when a courier becomes available."""
    client, db = ctx
    await register_courier("k-1", "Ali")
    await new_delivery("o-1")
    assert (await get_delivery(db, "o-1")).state == "WAITING_FOR_COURIER"
    body = await set_available(client, "k-1")
    assert body["current_delivery"]["id"] == "o-1"
    assert body["current_delivery"]["state"] == "COURIER_ASSIGNED"
    assigned = (await events(db))[-1]
    assert (assigned.type, assigned.payload) == (
        "CourierAssigned",
        {"deliveryId": "o-1", "orderId": "o-1", "courierId": "k-1", "courierName": "Ali"},
    )


async def test_longest_idle_courier_is_chosen(ctx) -> None:
    client, db = ctx
    for courier_id in ("k-1", "k-2", "k-3"):
        await register_courier(courier_id)
        await set_available(client, courier_id)
    async with db.session_factory() as session, session.begin():
        now = datetime.now(UTC)
        for courier_id, minutes in (("k-1", 5), ("k-2", 30), ("k-3", 10)):
            await session.execute(
                update(Courier)
                .where(Courier.id == courier_id)
                .values(idle_since=now - timedelta(minutes=minutes))
            )
    await new_delivery("o-1")
    await new_delivery("o-2")
    assert (await get_delivery(db, "o-1")).courier_id == "k-2"
    assert (await get_delivery(db, "o-2")).courier_id == "k-3"


async def test_busy_or_unavailable_couriers_are_skipped(ctx) -> None:
    client, db = ctx
    await register_courier("k-busy")
    await register_courier("k-off")  # never became available
    await set_available(client, "k-busy")
    await new_delivery("o-1")  # assigned to k-busy
    await new_delivery("o-2")
    assert (await get_delivery(db, "o-1")).courier_id == "k-busy"
    second = await get_delivery(db, "o-2")
    assert (second.state, second.courier_id) == ("WAITING_FOR_COURIER", None)


async def test_unavailable_courier_keeps_current_delivery(ctx) -> None:
    client, db = ctx
    await register_courier("k-1")
    await set_available(client, "k-1")
    await new_delivery("o-1")
    body = await set_available(client, "k-1", available=False)
    assert body["current_delivery"]["id"] == "o-1"
    await new_delivery("o-2")
    assert (await get_delivery(db, "o-2")).state == "WAITING_FOR_COURIER"


async def test_concurrent_deliveries_go_to_different_couriers(ctx) -> None:
    client, db = ctx
    for courier_id in ("k-1", "k-2"):
        await register_courier(courier_id)
        await set_available(client, courier_id)
    await asyncio.gather(new_delivery("o-1"), new_delivery("o-2"))
    couriers = {(await get_delivery(db, o)).courier_id for o in ("o-1", "o-2")}
    assert couriers == {"k-1", "k-2"}


# Without the lock 2 of 50 attempts lost the assignment; 20 attempts is a reasonable net.
@pytest.mark.parametrize("attempt", range(20))
async def test_availability_and_new_delivery_race_never_loses_assignment(ctx, attempt) -> None:
    """A courier becoming available while a delivery is opened must not lose the assignment."""
    client, db = ctx
    await register_courier("k-1")
    await order_created("o-1")
    await asyncio.gather(set_available(client, "k-1"), ticket_accepted("o-1"))
    delivery = await get_delivery(db, "o-1")
    assert (delivery.state, delivery.courier_id) == ("COURIER_ASSIGNED", "k-1")


# --- pickup / delivery ---


async def test_pickup_and_deliver_flow(ctx) -> None:
    """Pickup (ticket ready) -> deliver -> courier idle, the waiting delivery is assigned."""
    client, db = ctx
    await register_courier("k-1")
    await set_available(client, "k-1")
    await new_delivery("o-1")
    await new_delivery("o-2")  # courier busy, waits
    headers = courier("k-1")

    not_ready = await client.post(f"{BASE}/deliveries/o-1/pickup", headers=headers)
    assert not_ready.status_code == 409
    early_deliver = await client.post(f"{BASE}/deliveries/o-1/deliver", headers=headers)
    assert early_deliver.status_code == 409

    await handle("TicketReadyForPickup", orderId="o-1", restaurantId="r-1")
    picked = await client.post(f"{BASE}/deliveries/o-1/pickup", headers=headers)
    assert picked.status_code == 200 and picked.json()["state"] == "PICKED_UP"
    again = await client.post(f"{BASE}/deliveries/o-1/pickup", headers=headers)  # double click
    assert again.status_code == 200

    delivered = await client.post(f"{BASE}/deliveries/o-1/deliver", headers=headers)
    assert delivered.json()["state"] == "DELIVERED"
    # The courier became idle and the waiting o-2 was assigned right away.
    me = (await client.get(f"{BASE}/couriers/me", headers=headers)).json()
    assert me["current_delivery"]["id"] == "o-2"
    assert await event_types(db) == [
        "DeliveryScheduled",
        "CourierAssigned",
        "DeliveryScheduled",
        "DeliveryPickedUp",
        "DeliveryDelivered",
        "CourierAssigned",
    ]
    mine = (await client.get(f"{BASE}/deliveries/mine", headers=headers)).json()
    assert [(d["id"], d["state"]) for d in mine] == [
        ("o-2", "COURIER_ASSIGNED"),
        ("o-1", "DELIVERED"),
    ]
    assert mine[1]["delivery_address"] == "o-1 adresi"


async def test_roles_and_ownership(ctx) -> None:
    client, _ = ctx
    await register_courier("k-1")
    await register_courier("k-2")
    await set_available(client, "k-1")
    await new_delivery("o-1")
    assert (await client.get(f"{BASE}/couriers/me")).status_code == 401
    customer = as_user("c-1", "customer")
    assert (await client.get(f"{BASE}/couriers/me", headers=customer)).status_code == 403
    # Courier whose profile does not exist yet
    assert (await client.get(f"{BASE}/couriers/me", headers=courier("k-new"))).status_code == 404
    other = await client.post(f"{BASE}/deliveries/o-1/pickup", headers=courier("k-2"))
    assert other.status_code == 404
    assert (await client.get(f"{BASE}/deliveries/mine", headers=courier("k-2"))).json() == []


# --- courier releases a delivery ---


async def test_release_reassigns_to_next_courier(ctx) -> None:
    client, db = ctx
    await register_courier("k-1")
    await register_courier("k-2", name="Zeynep")
    await set_available(client, "k-1")
    await new_delivery("o-1")  # goes to k-1
    await set_available(client, "k-2")
    response = await client.post(f"{BASE}/deliveries/o-1/release", headers=courier("k-1"))
    assert response.status_code == 200, response.text
    assert (response.json()["available"], response.json()["current_delivery"]) == (False, None)
    k2 = (await client.get(f"{BASE}/couriers/me", headers=courier("k-2"))).json()
    assert k2["current_delivery"]["id"] == "o-1"
    released = [e for e in await events(db) if e.type == "CourierReleased"]
    assert [e.payload for e in released] == [
        {"deliveryId": "o-1", "orderId": "o-1", "courierId": "k-1"}
    ]
    assert (await event_types(db))[-2:] == ["CourierReleased", "CourierAssigned"]
    # The released delivery is no longer in k-1's list.
    assert (await client.get(f"{BASE}/deliveries/mine", headers=courier("k-1"))).json() == []


async def test_released_delivery_waits_without_free_courier(ctx) -> None:
    client, db = ctx
    await register_courier("k-1")
    await set_available(client, "k-1")
    await new_delivery("o-1")
    await client.post(f"{BASE}/deliveries/o-1/release", headers=courier("k-1"))
    async with db.session_factory() as session:
        delivery = await session.get(Delivery, "o-1")
        assert (delivery.state, delivery.courier_id) == ("WAITING_FOR_COURIER", None)
    # The courier is on a break; when available again they get the waiting delivery.
    me = await set_available(client, "k-1")
    assert me["current_delivery"]["id"] == "o-1"


async def test_release_rules(ctx) -> None:
    client, _ = ctx
    await register_courier("k-1")
    await register_courier("k-2")
    await set_available(client, "k-1")
    await new_delivery("o-1")
    other = await client.post(f"{BASE}/deliveries/o-1/release", headers=courier("k-2"))
    assert other.status_code == 404
    await handle("TicketReadyForPickup", orderId="o-1", restaurantId="r-1")
    await client.post(f"{BASE}/deliveries/o-1/pickup", headers=courier("k-1"))
    late = await client.post(f"{BASE}/deliveries/o-1/release", headers=courier("k-1"))
    assert late.status_code == 409
