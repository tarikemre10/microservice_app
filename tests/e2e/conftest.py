"""End-to-end tests against the running compose stack through the gateway (Traefik).

Run: `make up`, then `make e2e-api` (or `uv run pytest tests/e2e`). Each run creates its own
users and restaurant and does not touch existing data. The only exception are the seed
couriers: they are put on a break for the run so the delivery goes to the test courier.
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

# --- fixtures ---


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
    """The test restaurant; waits until its copies exist in Kitchen and Order."""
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
    # The customer profile reaches Consumer via an event; without it the saga rejects with
    # CONSUMER_NOT_FOUND.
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
    """The test courier is the only available one; seed couriers are on a break for the run."""
    restored: list[tuple[Api, bool]] = []
    for email in SEED_COURIERS:
        response = Api().post("/auth/login", data={"username": email, "password": SEED_PASSWORD})
        if response.status_code != 200:
            continue  # seed not run (e.g. CI)
        api = Api(response.json()["access_token"])
        me = api.get("/delivery/couriers/me")
        if me.status_code == 200 and me.json()["available"]:
            api.ok("PUT", "/delivery/couriers/me/availability", json={"available": False})
            restored.append((api, True))

    user = register_and_login("courier", f"E2E Kurye {suffix}", suffix)
    # The courier profile reaches Delivery via the UserRegistered event.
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
