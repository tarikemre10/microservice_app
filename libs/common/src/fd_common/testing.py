"""Shared helpers for integration tests.

Tests use the running compose infrastructure (Postgres 15432, Kafka 9094, MongoDB 27017).
Tests marked `requires_postgres` / `requires_kafka` / `requires_mongo` are skipped when it is
down. Each test creates a temporary database and drops it at the end.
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

# With REQUIRE_INFRA=1 (CI integration step, `make test-integration`) infra tests are never skipped;
# they fail loudly instead of silently "passing" when infra is unreachable.
REQUIRE_INFRA = os.environ.get("REQUIRE_INFRA") == "1"


def _requires(up: bool, reason: str) -> pytest.MarkDecorator:
    return pytest.mark.skipif(not up and not REQUIRE_INFRA, reason=reason)


requires_postgres = _requires(POSTGRES_UP, "compose Postgres çalışmıyor")
requires_kafka = _requires(KAFKA_UP, "compose Kafka çalışmıyor")
requires_mongo = _requires(MONGO_UP, "compose MongoDB çalışmıyor")


def mongo_url() -> str:
    """Root connection for tests; each test creates and drops its own temporary database."""
    return f"mongodb://root:{ENV['MONGO_ROOT_PASSWORD']}@localhost:{MONGO_PORT}/?authSource=admin"


def pg_url(db: str) -> str:
    return f"postgresql+asyncpg://postgres:{ENV['POSTGRES_PASSWORD']}@localhost:{PG_PORT}/{db}"


@asynccontextmanager
async def temporary_database(metadata: MetaData) -> AsyncIterator[Database]:
    """Creates a temporary database with the `metadata` tables; drops it on exit."""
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
    """Connects the service app to a temporary database and returns a client for it.

    The lifespan does not run (no Kafka); sent messages are checked in the outbox table.
    """
    async with temporary_database(metadata) as db:
        app.state.db = db
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            yield client, db


def as_user(user_id: str, role: str) -> dict[str, str]:
    """Identity headers added by the gateway (ForwardAuth)."""
    return {"X-User-Id": user_id, "X-User-Role": role}
