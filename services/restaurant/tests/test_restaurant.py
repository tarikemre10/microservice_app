"""Restaurant servisi: API, event'ler ve cache-aside davranışı (gerçek Postgres, sahte Redis)."""

import asyncio
from collections.abc import AsyncIterator
from typing import Any

import pytest
from fastapi import FastAPI
from fd_common import create_app
from fd_common.context import set_service_name
from fd_common.db import Database
from fd_common.messaging import OutboxMessage
from fd_common.testing import api_client, as_user, requires_postgres
from httpx import AsyncClient
from restaurant_service.api import router
from restaurant_service.cache import LIST_KEY, Cache, detail_key
from restaurant_service.config import Settings
from restaurant_service.models import Base, Restaurant
from sqlalchemy import select, update

pytestmark = requires_postgres
BASE = "/api/restaurants"
OWNER = as_user("owner-1", "restaurant")


class FakeRedis:
    """Bellekte çalışan, Redis'in kullandığımız üç komutunu taklit eden istemci."""

    def __init__(self) -> None:
        self.data: dict[str, str] = {}

    async def get(self, key: str) -> str | None:
        return self.data.get(key)

    async def set(self, key: str, value: str, ex: int | None = None) -> None:
        self.data[key] = value

    async def delete(self, *keys: str) -> None:
        for key in keys:
            self.data.pop(key, None)


class BrokenRedis:
    async def get(self, key: str) -> Any:
        raise ConnectionError("redis down")

    set = delete = get


def make_app(client: Any) -> FastAPI:
    set_service_name("restaurant")
    app = create_app(Settings(DATABASE_URL=None, KAFKA_BOOTSTRAP_SERVERS=None), routers=[router])
    app.state.cache = Cache(client)
    return app


@pytest.fixture
async def fake_redis() -> FakeRedis:
    return FakeRedis()


@pytest.fixture
async def ctx(fake_redis) -> AsyncIterator[tuple[AsyncClient, Database]]:
    async with api_client(make_app(fake_redis), Base.metadata) as pair:
        yield pair


def restaurant_body(**overrides: Any) -> dict[str, Any]:
    body = {
        "name": "Lezzet Durağı",
        "address": "Davutpaşa Cd. No:1, İstanbul",
        "minimum_order_amount": "150.00",
        "menu": [{"name": "Lahmacun", "price": "90.50"}, {"name": "Ayran", "price": "25"}],
    }
    return body | overrides


async def create(client: AsyncClient, headers=OWNER, **overrides: Any) -> dict[str, Any]:
    response = await client.post(BASE, json=restaurant_body(**overrides), headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


async def outbox(db: Database) -> list[OutboxMessage]:
    async with db.session_factory() as session:
        return list((await session.scalars(select(OutboxMessage).order_by(OutboxMessage.id))).all())


# --------------------------------------------------------------------------- oluşturma


async def test_create_publishes_restaurant_created(ctx) -> None:
    client, db = ctx
    body = await create(client)
    assert body["minimum_order_amount"] == "150.00"
    assert [(m["name"], m["price"]) for m in body["menu"]] == [
        ("Ayran", "25.00"),
        ("Lahmacun", "90.50"),
    ]
    [event] = await outbox(db)
    assert event.topic == "restaurant.events"
    assert (event.type, event.key) == ("RestaurantCreated", body["id"])
    payload = event.value["payload"]
    assert payload["ownerUserId"] == "owner-1"
    assert payload["minimumOrderAmount"] == "150.00"
    assert payload["menu"] == [
        {"id": m["id"], "name": m["name"], "price": m["price"]} for m in body["menu"]
    ]


async def test_second_restaurant_for_same_owner_is_409(ctx) -> None:
    client, _ = ctx
    await create(client)
    response = await client.post(BASE, json=restaurant_body(name="İkinci"), headers=OWNER)
    assert response.status_code == 409


async def test_concurrent_create_for_same_owner_is_409(ctx) -> None:
    """Aynı sahibin eşzamanlı iki isteği: kaybeden 500 değil 409 almalı, tek restoran açılır."""
    client, db = ctx
    responses = await asyncio.gather(
        client.post(BASE, json=restaurant_body(), headers=OWNER),
        client.post(BASE, json=restaurant_body(name="İkinci"), headers=OWNER),
    )
    assert sorted(r.status_code for r in responses) == [201, 409]
    async with db.session_factory() as session:
        assert len((await session.scalars(select(Restaurant))).all()) == 1
    assert len(await outbox(db)) == 1


@pytest.mark.parametrize("headers, status", [({}, 401), (as_user("c-1", "customer"), 403)])
async def test_only_restaurant_role_can_create(ctx, headers, status) -> None:
    client, _ = ctx
    assert (await client.post(BASE, json=restaurant_body(), headers=headers)).status_code == status


@pytest.mark.parametrize(
    "overrides",
    [
        {"menu": []},
        {"menu": [{"name": "Ayran", "price": "0"}]},
        {"menu": [{"name": "Ayran", "price": "10"}, {"name": "ayran ", "price": "12"}]},
        {"minimum_order_amount": "-1"},
        {"menu": [{"name": "Ayran", "price": "10.555"}]},
        {"name": ""},
        {"name": "   "},  # yalnızca boşluk
        {"address": " \t "},
        {"menu": [{"name": "  ", "price": "10"}]},
    ],
)
async def test_invalid_restaurant_is_422(ctx, overrides) -> None:
    client, _ = ctx
    response = await client.post(BASE, json=restaurant_body(**overrides), headers=OWNER)
    assert response.status_code == 422


async def test_mine(ctx) -> None:
    client, _ = ctx
    assert (await client.get(f"{BASE}/mine", headers=OWNER)).status_code == 404
    created = await create(client)
    mine = await client.get(f"{BASE}/mine", headers=OWNER)
    assert mine.json()["id"] == created["id"]


# --------------------------------------------------------------------------- menü


async def test_revise_menu_updates_adds_and_removes(ctx) -> None:
    client, db = ctx
    created = await create(client)
    lahmacun = next(m for m in created["menu"] if m["name"] == "Lahmacun")
    new_menu = [
        {"id": lahmacun["id"], "name": "Lahmacun", "price": "99.90"},  # güncelle
        {"name": "Künefe", "price": "140"},  # ekle (Ayran listede yok → silinir)
    ]
    url = f"{BASE}/{created['id']}/menu"
    response = await client.put(url, json={"menu": new_menu}, headers=OWNER)
    assert response.status_code == 200
    menu = response.json()["menu"]
    assert [(m["name"], m["price"]) for m in menu] == [
        ("Künefe", "140.00"),
        ("Lahmacun", "99.90"),
    ]
    assert next(m for m in menu if m["name"] == "Lahmacun")["id"] == lahmacun["id"]  # id korunur

    events = await outbox(db)
    assert [e.type for e in events] == ["RestaurantCreated", "MenuRevised"]
    assert events[1].value["payload"] == {"restaurantId": created["id"], "menu": menu}


async def test_revise_menu_permissions_and_unknown_ids(ctx) -> None:
    client, _ = ctx
    created = await create(client)
    url = f"{BASE}/{created['id']}/menu"
    menu = {"menu": [{"name": "Su", "price": "10"}]}
    other_owner = as_user("owner-2", "restaurant")
    assert (await client.put(url, json=menu, headers=other_owner)).status_code == 403
    assert (await client.put(url, json=menu, headers=as_user("c-1", "customer"))).status_code == 403
    assert (await client.put(f"{BASE}/nope/menu", json=menu, headers=OWNER)).status_code == 404
    bad = {"menu": [{"id": "not-in-menu", "name": "Su", "price": "10"}]}
    assert (await client.put(url, json=bad, headers=OWNER)).status_code == 422


# --------------------------------------------------------------------------- okuma + cache


async def test_reads_are_public_and_cached(ctx, fake_redis) -> None:
    client, db = ctx
    created = await create(client)

    listing = await client.get(BASE)  # token'sız: herkese açık
    assert listing.status_code == 200
    assert [r["name"] for r in listing.json()] == ["Lezzet Durağı"]
    assert "menu" not in listing.json()[0]
    detail = await client.get(f"{BASE}/{created['id']}")
    assert detail.json()["menu"] == created["menu"]
    assert LIST_KEY in fake_redis.data and detail_key(created["id"]) in fake_redis.data

    # DB'yi arkadan değiştir: ikinci okuma cache'ten geldiği için eski adı görür.
    async with db.session_factory() as session, session.begin():
        await session.execute(update(Restaurant).values(name="Değişti"))
    assert (await client.get(BASE)).json()[0]["name"] == "Lezzet Durağı"
    assert (await client.get(f"{BASE}/{created['id']}")).json()["name"] == "Lezzet Durağı"


async def test_writes_invalidate_cache(ctx, fake_redis) -> None:
    client, _ = ctx
    assert (await client.get(BASE)).json() == []  # boş liste cache'lendi
    created = await create(client)
    assert [r["id"] for r in (await client.get(BASE)).json()] == [created["id"]]

    await client.get(f"{BASE}/{created['id']}")
    await client.put(
        f"{BASE}/{created['id']}/menu",
        json={"menu": [{"name": "Su", "price": "10"}]},
        headers=OWNER,
    )
    assert detail_key(created["id"]) not in fake_redis.data
    detail = await client.get(f"{BASE}/{created['id']}")
    assert [m["name"] for m in detail.json()["menu"]] == ["Su"]


async def test_unknown_restaurant_is_404(ctx) -> None:
    client, _ = ctx
    assert (await client.get(f"{BASE}/nope")).status_code == 404


async def test_redis_down_falls_back_to_db() -> None:
    async with api_client(make_app(BrokenRedis()), Base.metadata) as (client, _):
        created = await create(client)
        assert (await client.get(BASE)).status_code == 200
        assert (await client.get(f"{BASE}/{created['id']}")).json()["name"] == "Lezzet Durağı"
