"""E2E testlerinin yardımcıları: gateway istemcisi, bekleme, sipariş akışı adımları."""

from __future__ import annotations

import os
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx

GATEWAY = os.environ.get("GATEWAY_URL", "http://localhost:8085").rstrip("/") + "/api"
PASSWORD = "E2eTest1234!"
SEED_PASSWORD = "Demo1234!"
SEED_COURIERS = ("ali.kurye@example.com", "zeynep.kurye@example.com")
SERVICES = ("auth", "consumers", "restaurants", "orders", "kitchen", "accounting", "delivery")
GOOD_CARD = "4111 1111 1111 1111"
DECLINED_CARD = "4111 1111 1111 0002"
MENU = [
    {"name": "Mercimek Çorbası", "price": "60.00"},
    {"name": "Pilav", "price": "45.50"},
    {"name": "Ayran", "price": "20.00"},
]
MINIMUM = "50.00"


def eventually[T](fn: Callable[[], T | None], timeout: float = 30, what: str = "") -> T:
    """Event'le gelen durumu (saga, CQRS kopyası) bekler; `fn` None dışında değer dönünce biter."""
    deadline = time.monotonic() + timeout
    last: Any = None
    while time.monotonic() < deadline:
        try:
            result = fn()
        except AssertionError as exc:  # fn içindeki assert'ler "henüz değil" demek
            last = exc
            result = None
        if result is not None:
            return result
        time.sleep(0.3)
    raise AssertionError(f"{timeout:.0f} sn içinde gerçekleşmedi: {what} (son: {last})")


class Api:
    """httpx sarmalayıcısı: 429'da `Retry-After` kadar bekleyip yeniden dener."""

    def __init__(self, token: str | None = None) -> None:
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        self.http = httpx.Client(base_url=GATEWAY, headers=headers, timeout=15)

    def request(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        while True:
            response = self.http.request(method, url, **kwargs)
            if response.status_code != 429:
                return response
            time.sleep(float(response.headers.get("Retry-After", "5")))

    def get(self, url: str, **kwargs: Any) -> httpx.Response:
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs: Any) -> httpx.Response:
        return self.request("POST", url, **kwargs)

    def put(self, url: str, **kwargs: Any) -> httpx.Response:
        return self.request("PUT", url, **kwargs)

    def ok(self, method: str, url: str, **kwargs: Any) -> Any:
        response = self.request(method, url, **kwargs)
        assert response.is_success, f"{method} {url} → {response.status_code} {response.text}"
        return response.json()


@dataclass
class User:
    email: str
    name: str
    role: str
    api: Api = field(repr=False)


def register_and_login(role: str, name: str, suffix: str) -> User:
    email = f"e2e-{role}-{suffix}@example.com"
    anon = Api()
    body = {"email": email, "password": PASSWORD, "full_name": name, "role": role}
    response = anon.post("/auth/register", json=body)
    assert response.status_code == 201, response.text
    return User(email, name, role, Api(login(email, PASSWORD)))


def login(email: str, password: str) -> str:
    response = Api().post("/auth/login", data={"username": email, "password": password})
    assert response.status_code == 200, f"giriş başarısız ({email}): {response.text}"
    return response.json()["access_token"]


def wait_for_gateway(timeout: float = 90) -> None:
    """`make up`'tan hemen sonra Traefik servisleri health check'le havuza almış olmayabilir."""
    anon = Api()
    for service in SERVICES:
        eventually(
            lambda s=service: anon.get(f"/{s}/health/ready").status_code == 200 or None,
            timeout,
            f"{service} gateway üzerinden hazır",
        )


# --------------------------------------------------------------------------- akış yardımcıları


def place_order(
    customer: User,
    restaurant: dict[str, Any],
    items: dict[str, int],
    card: str = GOOD_CARD,
    key: str | None = None,
) -> httpx.Response:
    """Sipariş verir. Order'daki restoran kopyası henüz yoksa (404, K80) kısa süre yeniden dener."""
    body = {
        "restaurant_id": restaurant["id"],
        "line_items": [
            {"menu_item_id": restaurant["items"][name]["id"], "quantity": qty}
            for name, qty in items.items()
        ],
        "delivery_address": "Yıldız Teknik Üniversitesi, Davutpaşa",
        "card_number": card,
    }
    headers = {"Idempotency-Key": key} if key else {}

    def attempt() -> httpx.Response | None:
        response = customer.api.post("/orders", json=body, headers=headers)
        return None if response.status_code == 404 else response

    return eventually(attempt, timeout=15, what="Order'da restoran kopyası")


def order_state(customer: User, order_id: str, *states: str) -> dict[str, Any]:
    """Order servisinde sipariş verilen durumlardan birine gelene kadar bekler."""

    def check() -> dict[str, Any] | None:
        order = customer.api.ok("GET", f"/orders/{order_id}")
        return order if order["state"] in states else None

    return eventually(check, what=f"sipariş {order_id[:8]} → {'/'.join(states)}")


def history(customer: User, order_id: str, code: str) -> dict[str, Any]:
    """Order History (CQRS okuma modeli) verilen duruma gelene kadar bekler."""

    def check() -> dict[str, Any] | None:
        response = customer.api.get(f"/order-history/{order_id}")
        if response.status_code == 404:
            return None
        doc = response.json()
        return doc if doc["status"]["code"] == code else None

    return eventually(check, what=f"okuma modeli {order_id[:8]} → {code}")


def ticket(owner: User, order_id: str, *states: str) -> dict[str, Any] | None:
    """Restoranın ticket'ı (aktif ya da verilen durumlarda), yoksa None."""
    query = [("state", s) for s in states] if states else None
    tickets = owner.api.ok("GET", "/kitchen/tickets", params=query)
    return next((t for t in tickets if t["order_id"] == order_id), None)


def ready_by(minutes: int = 30) -> str:
    return (datetime.now(UTC) + timedelta(minutes=minutes)).isoformat()


def accept(owner: User, order_id: str) -> dict[str, Any]:
    eventually(lambda: ticket(owner, order_id, "AWAITING_ACCEPTANCE"), what="ticket kabul bekliyor")
    return owner.api.ok(
        "POST", f"/kitchen/tickets/{order_id}/accept", json={"ready_by": ready_by()}
    )


def finish_delivery(owner: User, courier: User, order_id: str) -> None:
    """Kabul edilmiş siparişi sonuna kadar götürür (hazırla → hazır → al → teslim et).

    Yarım kalan teslimat, yığında sonradan müsait olan ilk kuryeye atanır ve sonraki koşuları
    (ya da arayüz testini) bozar; bu yüzden kabul edilen her sipariş test içinde kapatılır.
    """
    eventually(
        lambda: (
            (d := courier.api.ok("GET", "/delivery/couriers/me")["current_delivery"])
            and d["order_id"] == order_id
            and d
        ),
        what=f"teslimat {order_id[:8]} testin kuryesinde",
    )
    owner.api.ok("POST", f"/kitchen/tickets/{order_id}/preparing")
    owner.api.ok("POST", f"/kitchen/tickets/{order_id}/ready")
    eventually(
        lambda: (
            courier.api.ok("GET", "/delivery/couriers/me")["current_delivery"]["ready_for_pickup"]
            or None
        ),
        what="teslimat alınmaya hazır",
    )
    courier.api.ok("POST", f"/delivery/deliveries/{order_id}/pickup")
    courier.api.ok("POST", f"/delivery/deliveries/{order_id}/deliver")
