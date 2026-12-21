"""Uçtan uca testler: çalışan compose yığınına gateway (Traefik) üzerinden gider.

Çalıştırma: `make up` sonra `make e2e-api` (ya da `uv run pytest tests/e2e`).
Her koşu kendi kullanıcılarını ve restoranını oluşturur; yığındaki veriye dokunmaz. Tek istisna
seed kuryeleri: teslimat testin kuryesine gitsin diye koşu boyunca molaya alınırlar (K145).
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from support import (
    MENU,
    MINIMUM,
    SEED_COURIERS,
    SEED_PASSWORD,
    Api,
    User,
    eventually,
    register_and_login,
    wait_for_gateway,
)

# --------------------------------------------------------------------------- fixture'lar


@pytest.fixture(scope="session")
def suffix() -> str:
    return uuid.uuid4().hex[:8]


@pytest.fixture(scope="session", autouse=True)
def gateway() -> None:
    wait_for_gateway()


@pytest.fixture(scope="session")
def owner(suffix: str) -> User:
    return register_and_login("restaurant", f"E2E Sahip {suffix}", suffix)


@pytest.fixture(scope="session")
def restaurant(owner: User, suffix: str) -> dict[str, Any]:
    """Testin restoranı; Kitchen ve Order'daki kopyalar oluşana kadar beklenir (K80)."""
    body = {
        "name": f"E2E Lokanta {suffix}",
        "address": "Davutpaşa, Esenler",
        "minimum_order_amount": MINIMUM,
        "menu": MENU,
    }
    created = owner.api.ok("POST", "/restaurants", json=body)
    created["items"] = {m["name"]: m for m in created["menu"]}
    return created


def new_customer(name: str, suffix: str) -> User:
    user = register_and_login("customer", name, suffix)
    # Müşteri profili Consumer'a event'le gelir; yoksa saga CONSUMER_NOT_FOUND ile reddeder.
    eventually(
        lambda: user.api.get("/consumers/me").status_code == 200 or None,
        what="müşteri profili oluştu",
    )
    return user


@pytest.fixture(scope="session")
def customer(suffix: str) -> User:
    return new_customer(f"E2E Müşteri {suffix}", suffix)


@pytest.fixture(scope="session")
def other_customer(suffix: str) -> User:
    return new_customer(f"E2E Diğer {suffix}", f"{suffix}b")


@pytest.fixture(scope="session")
def courier(suffix: str) -> Iterator[User]:
    """Testin kuryesi tek müsait kurye olur; seed kuryeleri koşu boyunca molaya alınır."""
    restored: list[tuple[Api, bool]] = []
    for email in SEED_COURIERS:
        response = Api().post("/auth/login", data={"username": email, "password": SEED_PASSWORD})
        if response.status_code != 200:
            continue  # seed çalıştırılmamış (ör. CI)
        api = Api(response.json()["access_token"])
        me = api.get("/delivery/couriers/me")
        if me.status_code == 200 and me.json()["available"]:
            api.ok("PUT", "/delivery/couriers/me/availability", json={"available": False})
            restored.append((api, True))

    user = register_and_login("courier", f"E2E Kurye {suffix}", suffix)
    # Kurye profili Delivery'ye UserRegistered event'iyle gelir.
    eventually(
        lambda: user.api.get("/delivery/couriers/me").status_code == 200 or None,
        what="kurye profili oluştu",
    )
    me = user.api.ok("PUT", "/delivery/couriers/me/availability", json={"available": True})
    stale = me["current_delivery"]
    assert stale is None, (
        "Yığında kuryesi atanmamış eski bir teslimat var ve testin kuryesine gitti "
        f"({stale['restaurant_name']}). Temiz yığın için: make clean && make up"
    )
    yield user

    user.api.put("/delivery/couriers/me/availability", json={"available": False})
    for api, available in restored:
        api.put("/delivery/couriers/me/availability", json={"available": available})
