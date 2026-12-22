"""Order servisi: menü kopyası handler'ları ve sipariş API'si (Kafka'sız, gerçek Postgres)."""

import asyncio
from collections.abc import AsyncIterator
from typing import Any

import pytest
from fd_common import create_app
from fd_common.context import set_service_name
from fd_common.db import Database
from fd_common.messaging import Envelope, MessageKind, OutboxMessage
from fd_common.testing import api_client, as_user, requires_postgres
from httpx import AsyncClient
from order_service.api import router
from order_service.config import Settings
from order_service.handlers import consumer
from order_service.models import Base, Order, ReplicaRestaurant
from sqlalchemy import select

pytestmark = requires_postgres
BASE = "/api/orders"
CUSTOMER = as_user("c-1", "customer")
MENU = [
    {"id": "m-lahmacun", "name": "Lahmacun", "price": "90.50"},
    {"id": "m-ayran", "name": "Ayran", "price": "25.00"},
]


@pytest.fixture
async def ctx() -> AsyncIterator[tuple[AsyncClient, Database]]:
    set_service_name("order")
    app = create_app(Settings(DATABASE_URL=None, KAFKA_BOOTSTRAP_SERVERS=None), routers=[router])
    async with api_client(app, Base.metadata) as (client, db):
        consumer.attach_db(db)
        yield client, db


def restaurant_created(menu: list[dict[str, str]] = MENU, minimum: str = "150.00") -> Envelope:
    return Envelope(
        type="RestaurantCreated",
        kind=MessageKind.EVENT,
        source="restaurant",
        payload={
            "restaurantId": "r-1",
            "ownerUserId": "owner-1",
            "name": "Lezzet Durağı",
            "address": "Davutpaşa Cd. No:1",
            "minimumOrderAmount": minimum,
            "menu": menu,
        },
    )


def menu_revised(menu: list[dict[str, str]], restaurant_id: str = "r-1") -> Envelope:
    return Envelope(
        type="MenuRevised",
        kind=MessageKind.EVENT,
        source="restaurant",
        payload={"restaurantId": restaurant_id, "menu": menu},
    )


async def replica_menu(db: Database) -> dict[str, tuple[str, str]]:
    async with db.session_factory() as session:
        restaurant = await session.get(ReplicaRestaurant, "r-1")
        assert restaurant is not None
        return {m.id: (m.name, str(m.price)) for m in restaurant.menu}


async def outbox(db: Database, kind: str | None = None) -> list[OutboxMessage]:
    """Outbox'taki mesajlar; `kind` verilirse yalnızca event/command."""
    query = select(OutboxMessage).order_by(OutboxMessage.id)
    if kind:
        query = query.where(OutboxMessage.kind == kind)
    async with db.session_factory() as session:
        return list((await session.scalars(query)).all())


def order_body(**overrides: Any) -> dict[str, Any]:
    body = {
        "restaurant_id": "r-1",
        "line_items": [
            {"menu_item_id": "m-lahmacun", "quantity": 2},
            {"menu_item_id": "m-ayran", "quantity": 1},
        ],
        "delivery_address": "Yıldız Kampüsü, Beşiktaş",
        "card_number": "4111 1111 1111 1111",
    }
    return body | overrides


# --------------------------------------------------------------------------- menü kopyası


async def test_restaurant_created_builds_replica_idempotently(ctx) -> None:
    _, db = ctx
    event = restaurant_created()
    assert await consumer.handle(event)
    assert not await consumer.handle(event)  # aynı mesaj tekrar → atlanır
    assert await consumer.handle(restaurant_created())  # farklı message_id, aynı içerik
    assert await replica_menu(db) == {
        "m-lahmacun": ("Lahmacun", "90.50"),
        "m-ayran": ("Ayran", "25.00"),
    }


async def test_menu_revised_replaces_whole_menu(ctx) -> None:
    _, db = ctx
    await consumer.handle(restaurant_created())
    new_menu = [
        {"id": "m-lahmacun", "name": "Lahmacun", "price": "99.00"},
        {"id": "m-kunefe", "name": "Künefe", "price": "120.00"},
    ]
    await consumer.handle(menu_revised(new_menu))
    await consumer.handle(menu_revised(new_menu))
    assert await replica_menu(db) == {
        "m-lahmacun": ("Lahmacun", "99.00"),
        "m-kunefe": ("Künefe", "120.00"),
    }


async def test_menu_revised_for_unknown_restaurant_is_ignored(ctx) -> None:
    _, db = ctx
    assert await consumer.handle(menu_revised(MENU, restaurant_id="r-unknown"))
    async with db.session_factory() as session:
        assert (await session.scalars(select(ReplicaRestaurant))).all() == []


# --------------------------------------------------------------------------- sipariş API'si


async def test_create_order_requires_customer(ctx) -> None:
    client, _ = ctx
    assert (await client.post(BASE, json=order_body())).status_code == 401
    restaurant_user = as_user("owner-1", "restaurant")
    response = await client.post(BASE, json=order_body(), headers=restaurant_user)
    assert response.status_code == 403


async def test_create_order_happy_path(ctx) -> None:
    client, db = ctx
    await consumer.handle(restaurant_created())
    response = await client.post(BASE, json=order_body(), headers=CUSTOMER)
    assert response.status_code == 201, response.text
    order = response.json()
    assert order["state"] == "APPROVAL_PENDING"
    assert order["total"] == "206.00"  # fiyatlar menü kopyasından
    assert order["card_last4"] == "1111"
    assert order["restaurant_name"] == "Lezzet Durağı"
    assert [(li["name"], li["quantity"]) for li in order["line_items"]] == [
        ("Lahmacun", 2),
        ("Ayran", 1),
    ]

    [message] = await outbox(db, "event")
    assert (message.topic, message.key, message.type) == (
        "order.events",
        order["id"],
        "OrderCreated",
    )
    payload = Envelope.model_validate(message.value).payload
    assert payload == {
        "orderId": order["id"],
        "consumerId": "c-1",
        "restaurantId": "r-1",
        "restaurantName": "Lezzet Durağı",
        "lineItems": [
            {"menuItemId": "m-lahmacun", "name": "Lahmacun", "price": "90.50", "quantity": 2},
            {"menuItemId": "m-ayran", "name": "Ayran", "price": "25.00", "quantity": 1},
        ],
        "total": "206.00",
        "deliveryAddress": "Yıldız Kampüsü, Beşiktaş",
    }
    # Tam kart numarası hiçbir yerde yok: ne event'te ne de sipariş tablosunda.
    assert "4111111111111111" not in str(message.value)
    async with db.session_factory() as session:
        stored = await session.get(Order, order["id"])
        assert stored is not None and stored.card_last4 == "1111"

    detail = await client.get(f"{BASE}/{order['id']}", headers=CUSTOMER)
    assert detail.status_code == 200
    assert detail.json() == order


async def test_client_cannot_set_prices(ctx) -> None:
    client, _ = ctx
    await consumer.handle(restaurant_created())
    body = order_body()
    body["line_items"][0]["price"] = "0.01"  # bilinmeyen alan yok sayılır
    response = await client.post(BASE, json=body, headers=CUSTOMER)
    assert response.json()["total"] == "206.00"


@pytest.mark.parametrize(
    ("overrides", "code"),
    [
        ({"line_items": [{"menu_item_id": "m-pizza", "quantity": 2}]}, "UNKNOWN_MENU_ITEM"),
        ({"line_items": [{"menu_item_id": "m-lahmacun", "quantity": 1}]}, "BELOW_MINIMUM"),
    ],
)
async def test_invalid_order_is_rejected_without_event(ctx, overrides, code) -> None:
    client, db = ctx
    await consumer.handle(restaurant_created())
    response = await client.post(BASE, json=order_body(**overrides), headers=CUSTOMER)
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == code
    assert await outbox(db) == []


@pytest.mark.parametrize(
    "overrides",
    [
        {"card_number": "4111 1111 1111"},  # 12 hane
        {"card_number": "4111-1111-1111-abcd"},
        {"line_items": []},
        {"line_items": [{"menu_item_id": "m-ayran", "quantity": 0}]},
        {"delivery_address": ""},
        {"delivery_address": "   \t "},  # yalnızca boşluk
    ],
)
async def test_malformed_request_is_rejected(ctx, overrides) -> None:
    client, _ = ctx
    await consumer.handle(restaurant_created())
    response = await client.post(BASE, json=order_body(**overrides), headers=CUSTOMER)
    assert response.status_code == 422


async def test_unknown_restaurant_returns_404(ctx) -> None:
    client, _ = ctx
    response = await client.post(BASE, json=order_body(), headers=CUSTOMER)
    assert response.status_code == 404


async def test_idempotency_key_prevents_duplicate_orders(ctx) -> None:
    client, db = ctx
    await consumer.handle(restaurant_created())
    headers = CUSTOMER | {"Idempotency-Key": "k-1"}
    first = await client.post(BASE, json=order_body(), headers=headers)
    second = await client.post(BASE, json=order_body(), headers=headers)
    assert (first.status_code, second.status_code) == (201, 200)
    assert first.json() == second.json()
    # Aynı anahtar başka müşteride ayrı siparişe karşılık gelir.
    other = await client.post(
        BASE, json=order_body(), headers=as_user("c-2", "customer") | {"Idempotency-Key": "k-1"}
    )
    assert other.status_code == 201
    # Anahtarsız istekler her seferinde yeni sipariş açar.
    assert (await client.post(BASE, json=order_body(), headers=CUSTOMER)).status_code == 201
    assert [m.type for m in await outbox(db, "event")] == ["OrderCreated"] * 3
    # Her sipariş için bir saga başlar (ilk komut VerifyConsumer).
    assert [m.type for m in await outbox(db, "command")] == ["VerifyConsumer"] * 3


async def test_concurrent_requests_with_same_key_create_one_order(ctx) -> None:
    client, db = ctx
    await consumer.handle(restaurant_created())
    headers = CUSTOMER | {"Idempotency-Key": "k-race"}
    responses = await asyncio.gather(
        *(client.post(BASE, json=order_body(), headers=headers) for _ in range(5))
    )
    assert sorted(r.status_code for r in responses) == [200, 200, 200, 200, 201]
    assert len({r.json()["id"] for r in responses}) == 1
    assert len(await outbox(db, "event")) == 1
    assert len(await outbox(db, "command")) == 1


async def test_customer_cannot_see_others_orders(ctx) -> None:
    client, _ = ctx
    await consumer.handle(restaurant_created())
    order_id = (await client.post(BASE, json=order_body(), headers=CUSTOMER)).json()["id"]
    other = as_user("c-2", "customer")
    assert (await client.get(f"{BASE}/{order_id}", headers=other)).status_code == 404
    assert (await client.get(f"{BASE}/nope", headers=CUSTOMER)).status_code == 404


async def test_delivery_address_is_trimmed(ctx) -> None:
    client, _ = ctx
    await consumer.handle(restaurant_created())
    body = order_body(delivery_address="  Yıldız Kampüsü  ")
    response = await client.post(BASE, json=body, headers=CUSTOMER)
    assert response.status_code == 201, response.text
    assert response.json()["delivery_address"] == "Yıldız Kampüsü"
