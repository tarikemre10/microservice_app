"""MongoDB bağlantısı: açılışta bağlanır, indeksleri kurar, readiness kontrolü ekler."""

from fastapi import FastAPI
from pymongo import AsyncMongoClient
from pymongo.asynchronous.collection import AsyncCollection
from pymongo.asynchronous.database import AsyncDatabase

from order_history_service.config import settings
from order_history_service.projections import consumer


async def prepare(db: AsyncDatabase) -> AsyncCollection:
    orders = db["orders"]
    # Müşterinin listesi: consumerId'ye göre, en yeni önce.
    await orders.create_index([("consumerId", 1), ("createdAt", -1)])
    return orders


async def open_mongo(app: FastAPI) -> None:
    client: AsyncMongoClient = AsyncMongoClient(
        settings.MONGO_URL, serverSelectionTimeoutMS=3000, tz_aware=True
    )
    db = client[settings.MONGO_DB]
    orders = await prepare(db)
    app.state.mongo_client = client
    app.state.orders = orders
    consumer.attach(orders)

    async def ping() -> None:
        await db.command("ping")

    app.state.readiness_checks["mongo"] = ping


async def close_mongo(app: FastAPI) -> None:
    await app.state.mongo_client.close()
