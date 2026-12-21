"""Demo verisi (Aşama 12): `make seed`.

Her şey gateway üzerinden, gerçek kullanıcı gibi yapılır: kayıt → giriş → restoran/menü →
kurye müsaitliği. Böylece `UserRegistered` ve `RestaurantCreated` event'leri Consumer, Order,
Kitchen ve Delivery'deki kopyalara normal yoldan ulaşır.

Tekrar çalıştırmak güvenlidir: kayıtlı e-posta (409) ve restoranı olan sahip atlanır.
Gateway adresi: GATEWAY_URL (varsayılan http://localhost:8085).
"""

import asyncio
import os
import sys

import httpx

GATEWAY = os.environ.get("GATEWAY_URL", "http://localhost:8085").rstrip("/") + "/api"
PASSWORD = "Demo1234!"

RESTAURANTS = [
    {
        "owner": ("kebap@example.com", "Halil Usta"),
        "name": "Davutpaşa Kebap Evi",
        "address": "Davutpaşa Cad. No: 12, Esenler",
        "minimum_order_amount": "0",
        "menu": [
            ("Adana Kebap", "280"),
            ("Urfa Kebap", "270"),
            ("Lahmacun", "90"),
            ("Mercimek Çorbası", "80"),
            ("Künefe", "150"),
            ("Ayran", "30"),
        ],
    },
    {
        "owner": ("pide@example.com", "Hatice Karadeniz"),
        "name": "Yıldız Pide Salonu",
        "address": "Barbaros Bulvarı No: 45, Beşiktaş",
        "minimum_order_amount": "150",
        "menu": [
            ("Kıymalı Pide", "180"),
            ("Kaşarlı Pide", "170"),
            ("Karışık Pide", "220"),
            ("Sütlaç", "90"),
            ("Çay", "15"),
        ],
    },
    {
        "owner": ("evyemekleri@example.com", "Fatma Boğaziçi"),
        "name": "Boğaz Ev Yemekleri",
        "address": "Ortaköy Mah. Dereboyu Sok. No: 3, Beşiktaş",
        "minimum_order_amount": "0",
        "menu": [
            ("Kuru Fasulye", "140"),
            ("Pilav", "60"),
            ("İzmir Köfte", "200"),
            ("Cacık", "50"),
            ("Revani", "85"),
        ],
    },
]
CUSTOMERS = [("ayse@example.com", "Ayşe Yılmaz"), ("mehmet@example.com", "Mehmet Demir")]
COURIERS = [("ali.kurye@example.com", "Ali Kaya"), ("zeynep.kurye@example.com", "Zeynep Çelik")]


async def request(client: httpx.AsyncClient, method: str, url: str, **kwargs) -> httpx.Response:
    """Gateway'in rate limit'ine (429) takılırsa söylenen süre kadar bekleyip yeniden dener."""
    while True:
        response = await client.request(method, url, **kwargs)
        if response.status_code != 429:
            return response
        wait = float(response.headers.get("Retry-After", "5"))
        print(f"  (rate limit, {wait:.0f} sn bekleniyor)")
        await asyncio.sleep(wait)


async def register(client: httpx.AsyncClient, email: str, name: str, role: str) -> str:
    body = {"email": email, "password": PASSWORD, "full_name": name, "role": role}
    response = await request(client, "POST", "/auth/register", json=body)
    if response.status_code not in (201, 409):
        sys.exit(f"kayıt başarısız ({email}): {response.status_code} {response.text}")
    return "eklendi" if response.status_code == 201 else "zaten var"


async def login(client: httpx.AsyncClient, email: str) -> dict[str, str]:
    data = {"username": email, "password": PASSWORD}
    response = await request(client, "POST", "/auth/login", data=data)
    if response.status_code != 200:
        sys.exit(f"giriş başarısız ({email}): {response.status_code} {response.text}")
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


async def until_ok(call, attempts: int = 30) -> httpx.Response:
    """Kopyalara event'le ulaşan veri için (ör. kurye Delivery'ye henüz gelmedi) bekler."""
    for _ in range(attempts):
        response = await call()
        if response.status_code == 200:
            return response
        await asyncio.sleep(0.5)
    return response


SERVICES = ("auth", "restaurants", "consumers", "delivery")


async def wait_for_gateway(client: httpx.AsyncClient, limit_seconds: float = 60) -> None:
    """`make up`'tan hemen sonra Traefik servisleri health check'le havuza almış olmayabilir."""
    deadline = asyncio.get_running_loop().time() + limit_seconds
    for service in SERVICES:
        while True:
            try:
                response = await client.get(f"/{service}/health/ready")
                if response.status_code == 200:
                    break
            except httpx.TransportError:
                pass
            if asyncio.get_running_loop().time() > deadline:
                sys.exit(f"gateway üzerinden {service} servisine ulaşılamadı")
            await asyncio.sleep(1)


async def main() -> None:
    async with httpx.AsyncClient(base_url=GATEWAY, timeout=10) as client:
        await wait_for_gateway(client)
        print("Restoranlar")
        for r in RESTAURANTS:
            email, owner = r["owner"]
            status = await register(client, email, owner, "restaurant")
            headers = await login(client, email)
            mine = await request(client, "GET", "/restaurants/mine", headers=headers)
            if mine.status_code == 200:
                print(f"  {r['name']:<22} zaten var  (sahibi {email}, kullanıcı {status})")
                continue
            body = {
                "name": r["name"],
                "address": r["address"],
                "minimum_order_amount": r["minimum_order_amount"],
                "menu": [{"name": n, "price": p} for n, p in r["menu"]],
            }
            created = await request(client, "POST", "/restaurants", json=body, headers=headers)
            if created.status_code != 201:
                sys.exit(f"restoran oluşturulamadı: {created.status_code} {created.text}")
            print(f"  {r['name']:<22} eklendi    ({len(r['menu'])} ürün, sahibi {email})")

        print("Müşteriler")
        for email, name in CUSTOMERS:
            print(f"  {email:<26} {await register(client, email, name, 'customer')}")

        print("Kuryeler")
        for email, name in COURIERS:
            status = await register(client, email, name, "courier")
            headers = await login(client, email)
            available = await until_ok(
                lambda h=headers: client.put(
                    "/delivery/couriers/me/availability", headers=h, json={"available": True}
                )
            )
            mark = "müsait" if available.status_code == 200 else f"HATA {available.status_code}"
            print(f"  {email:<26} {status}, {mark}")

    print(f"\nTüm demo hesaplarının şifresi: {PASSWORD}")


if __name__ == "__main__":
    asyncio.run(main())
