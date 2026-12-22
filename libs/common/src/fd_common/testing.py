"""Entegrasyon testleri için ortak yardımcılar.

Testler çalışan compose altyapısını (Postgres 15432, Kafka 9094, MongoDB 27017) kullanır;
altyapı kapalıysa `requires_postgres` / `requires_kafka` / `requires_mongo` ile işaretli testler
atlanır. Her test geçici bir veritabanı açar ve sonunda siler.
"""

import os
import socket
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import MetaData, text
from sqlalchemy.ext.asyncio import create_async_engine

from fd_common.db import Database


def _find_env_file() -> Path | None:
    for parent in Path(__file__).resolve().parents:
        candidate = parent / ".env"
        if candidate.exists() and (parent / "compose.yml").exists():
            return candidate
    return None


def _load_env() -> dict[str, str]:
    values = dict(os.environ)
    env_file = _find_env_file()
    if env_file is not None:
        for line in env_file.read_text().splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                values.setdefault(k.strip(), v.strip())
    return values


ENV = _load_env()
PG_PORT = int(ENV.get("POSTGRES_PORT", "15432"))
KAFKA_PORT = int(ENV.get("KAFKA_EXTERNAL_PORT", "9094"))
KAFKA = f"localhost:{KAFKA_PORT}"


def reachable(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("localhost", port)) == 0


MONGO_PORT = int(ENV.get("MONGO_PORT", "27017"))

POSTGRES_UP = "POSTGRES_PASSWORD" in ENV and reachable(PG_PORT)
KAFKA_UP = reachable(KAFKA_PORT)
MONGO_UP = "MONGO_ROOT_PASSWORD" in ENV and reachable(MONGO_PORT)

# REQUIRE_INFRA=1 (CI'daki entegrasyon adımı, `make test-integration`): altyapı testleri hiç
# atlanmaz; altyapıya ulaşılamazsa sessizce "geçmek" yerine açıkça başarısız olurlar.
REQUIRE_INFRA = os.environ.get("REQUIRE_INFRA") == "1"


def _requires(up: bool, reason: str) -> pytest.MarkDecorator:
    return pytest.mark.skipif(not up and not REQUIRE_INFRA, reason=reason)


requires_postgres = _requires(POSTGRES_UP, "compose Postgres çalışmıyor")
requires_kafka = _requires(KAFKA_UP, "compose Kafka çalışmıyor")
requires_mongo = _requires(MONGO_UP, "compose MongoDB çalışmıyor")


def mongo_url() -> str:
    """Testler için root bağlantısı; her test kendi geçici veritabanını açıp siler."""
    return f"mongodb://root:{ENV['MONGO_ROOT_PASSWORD']}@localhost:{MONGO_PORT}/?authSource=admin"


def pg_url(db: str) -> str:
    return f"postgresql+asyncpg://postgres:{ENV['POSTGRES_PASSWORD']}@localhost:{PG_PORT}/{db}"


@asynccontextmanager
async def temporary_database(metadata: MetaData) -> AsyncIterator[Database]:
    """Geçici bir veritabanı açar, `metadata` tablolarını kurar; çıkışta siler."""
    name = f"test_{uuid.uuid4().hex[:12]}"
    admin = create_async_engine(pg_url("postgres"), isolation_level="AUTOCOMMIT")
    async with admin.connect() as conn:
        await conn.execute(text(f'CREATE DATABASE "{name}"'))
    database = Database(pg_url(name))
    try:
        async with database.engine.begin() as conn:
            await conn.run_sync(metadata.create_all)
        yield database
    finally:
        await database.dispose()
        async with admin.connect() as conn:
            await conn.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))
        await admin.dispose()


@asynccontextmanager
async def api_client(
    app: FastAPI, metadata: MetaData
) -> AsyncIterator[tuple[AsyncClient, Database]]:
    """Servis uygulamasını geçici bir veritabanına bağlar ve ona istek atan bir istemci döner.

    Lifespan çalışmaz (Kafka'ya bağlanılmaz); gönderilen mesajlar outbox tablosundan kontrol edilir.
    """
    async with temporary_database(metadata) as db:
        app.state.db = db
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            yield client, db


def as_user(user_id: str, role: str) -> dict[str, str]:
    """Gateway'in (ForwardAuth) eklediği kimlik header'ları."""
    return {"X-User-Id": user_id, "X-User-Role": role}
