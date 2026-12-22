"""Auth API testleri: gerçek Postgres'te geçici bir veritabanı kullanır (altyapı yoksa atlanır).

Gateway'in rolü elle oynanır: /verify'ın döndürdüğü X-User-* header'ları /me isteğine eklenir.
"""

import asyncio
from collections.abc import AsyncIterator

import pytest
from auth_service.config import Settings
from auth_service.models import Base, User
from fd_common import create_app
from fd_common.db import Database
from fd_common.messaging import OutboxMessage
from fd_common.testing import api_client, requires_postgres
from httpx import AsyncClient
from sqlalchemy import select

pytestmark = requires_postgres

PREFIX = "/api/auth"


@pytest.fixture
async def ctx() -> AsyncIterator[tuple[AsyncClient, Database]]:
    from auth_service.api import router

    app = create_app(Settings(DATABASE_URL=None, KAFKA_BOOTSTRAP_SERVERS=None), routers=[router])
    async with api_client(app, Base.metadata) as pair:
        yield pair


async def register(client: AsyncClient, email: str = "Ayse@Example.com", role: str = "customer"):
    return await client.post(
        f"{PREFIX}/register",
        json={"email": email, "password": "s3cret-pass", "full_name": "Ayşe Yılmaz", "role": role},
    )


async def login(client: AsyncClient, email: str = "ayse@example.com", password="s3cret-pass"):
    return await client.post(f"{PREFIX}/login", data={"username": email, "password": password})


async def test_register_creates_user_and_outbox_event(ctx) -> None:
    client, db = ctx
    response = await register(client)
    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "ayse@example.com"  # küçük harfe çevrilir
    assert body["role"] == "customer"
    assert "password" not in str(body)

    async with db.session_factory() as session:
        user = await session.get(User, body["id"])
        assert user is not None and user.password_hash.startswith("$argon2id$")
        rows = (await session.scalars(select(OutboxMessage))).all()
    assert len(rows) == 1
    event = rows[0]
    assert (event.topic, event.type, event.key) == ("auth.events", "UserRegistered", body["id"])
    assert event.value["payload"] == {
        "userId": body["id"],
        "role": "customer",
        "name": "Ayşe Yılmaz",
        "email": "ayse@example.com",
    }


async def test_duplicate_email_is_409(ctx) -> None:
    client, _ = ctx
    assert (await register(client)).status_code == 201
    assert (await register(client, email="AYSE@example.com")).status_code == 409


async def test_concurrent_duplicate_register_is_409(ctx) -> None:
    """Aynı e-postayla eşzamanlı iki kayıt: ikisi de ön kontrolü geçer, unique kısıtı yakalar.
    Kaybeden istek 500 değil 409 almalı; tek kullanıcı ve tek event oluşmalı."""
    client, db = ctx
    responses = await asyncio.gather(register(client), register(client))
    assert sorted(r.status_code for r in responses) == [201, 409]
    async with db.session_factory() as session:
        assert len((await session.scalars(select(User))).all()) == 1
        assert len((await session.scalars(select(OutboxMessage))).all()) == 1


@pytest.mark.parametrize(
    "body",
    [
        {"email": "x@example.com", "password": "short", "full_name": "X", "role": "customer"},
        {"email": "x@example.com", "password": "long-enough", "full_name": "X", "role": "admin"},
        {"email": "not-an-email", "password": "long-enough", "full_name": "X", "role": "courier"},
        {"email": "x@example.com", "password": "long-enough", "full_name": "  ", "role": "courier"},
    ],
)
async def test_invalid_register_is_422(ctx, body) -> None:
    client, _ = ctx
    assert (await client.post(f"{PREFIX}/register", json=body)).status_code == 422


async def test_login_success_and_failures(ctx) -> None:
    client, _ = ctx
    await register(client)
    ok = await login(client, email="AYSE@example.com")
    assert ok.status_code == 200
    assert ok.json()["token_type"] == "bearer"

    assert (await login(client, password="wrong-pass")).status_code == 401
    assert (await login(client, email="nobody@example.com")).status_code == 401


async def test_verify_and_me_flow(ctx) -> None:
    client, _ = ctx
    user_id = (await register(client, role="restaurant")).json()["id"]
    token = (await login(client)).json()["access_token"]

    # Token yok → anonim geçer, header eklenmez.
    anon = await client.get(f"{PREFIX}/verify")
    assert anon.status_code == 200
    assert "x-user-id" not in anon.headers

    # Geçerli token → kimlik header'ları.
    ok = await client.get(f"{PREFIX}/verify", headers={"Authorization": f"Bearer {token}"})
    assert ok.status_code == 200
    assert ok.headers["x-user-id"] == user_id
    assert ok.headers["x-user-role"] == "restaurant"

    # Bozuk token / yanlış şema → 401.
    for value in (f"Bearer {token}x", f"Basic {token}", "Bearer"):
        bad = await client.get(f"{PREFIX}/verify", headers={"Authorization": value})
        assert bad.status_code == 401

    # Gateway'in eklediği header'larla /me.
    gateway_headers = {
        "X-User-Id": ok.headers["x-user-id"],
        "X-User-Role": ok.headers["x-user-role"],
    }
    me = await client.get(f"{PREFIX}/me", headers=gateway_headers)
    assert me.status_code == 200
    assert me.json()["full_name"] == "Ayşe Yılmaz"

    assert (await client.get(f"{PREFIX}/me")).status_code == 401
