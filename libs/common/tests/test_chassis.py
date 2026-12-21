import json
import logging

import pytest
from fastapi import APIRouter
from fastapi.testclient import TestClient
from fd_common import BaseServiceSettings, create_app
from fd_common.context import request_id_var
from fd_common.logging import JsonFormatter
from fd_common.messaging import BaseMessageConsumer, MessageConsumer
from fd_common.testing import KAFKA, requires_kafka


def make_settings(**overrides: str) -> BaseServiceSettings:
    return BaseServiceSettings(SERVICE_NAME="test", API_PREFIX="/api/test", **overrides)


def make_client(readiness_checks=None) -> TestClient:
    router = APIRouter()

    @router.get("/whoami")
    async def whoami() -> dict[str, str | None]:
        return {"request_id": request_id_var.get()}

    app = create_app(make_settings(), routers=[router], readiness_checks=readiness_checks)
    return TestClient(app)


# --- config ---------------------------------------------------------------


def test_database_url_uses_asyncpg_driver() -> None:
    settings = make_settings(DATABASE_URL="postgresql://u:p@db:5432/x")
    assert settings.DATABASE_URL == "postgresql+asyncpg://u:p@db:5432/x"


def test_api_prefix_is_normalized() -> None:
    assert BaseServiceSettings(SERVICE_NAME="t", API_PREFIX="api/x/").API_PREFIX == "/api/x"


# --- JSON log ---------------------------------------------------------------


def test_json_formatter_includes_service_request_id_and_extras() -> None:
    record = logging.LogRecord("x", logging.INFO, __file__, 1, "hello %s", ("world",), None)
    record.order_id = 42
    token = request_id_var.set("abc-123")
    try:
        line = json.loads(JsonFormatter("auth").format(record))
    finally:
        request_id_var.reset(token)
    assert line["service"] == "auth"
    assert line["level"] == "INFO"
    assert line["message"] == "hello world"
    assert line["request_id"] == "abc-123"
    assert line["order_id"] == 42


# --- correlation id ---------------------------------------------------------


def test_request_id_is_generated_when_missing() -> None:
    with make_client() as client:
        response = client.get("/api/test/whoami")
    request_id = response.headers["x-request-id"]
    assert len(request_id) == 32
    assert response.json()["request_id"] == request_id


def test_incoming_request_id_is_reused() -> None:
    with make_client() as client:
        response = client.get("/api/test/whoami", headers={"X-Request-ID": "trace-1"})
    assert response.headers["x-request-id"] == "trace-1"
    assert response.json()["request_id"] == "trace-1"


def test_invalid_request_id_is_replaced() -> None:
    with make_client() as client:
        response = client.get("/api/test/whoami", headers={"X-Request-ID": "bad id!"})
    assert response.headers["x-request-id"] != "bad id!"


# --- health -----------------------------------------------------------------


def test_live() -> None:
    with make_client() as client:
        response = client.get("/api/test/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ready_ok() -> None:
    async def ok() -> None:
        return None

    with make_client({"dep": ok}) as client:
        response = client.get("/api/test/health/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "checks": {"dep": "ok"}}


def test_ready_fails_when_a_check_fails() -> None:
    async def broken() -> None:
        raise ConnectionError("down")

    with make_client({"dep": broken}) as client:
        response = client.get("/api/test/health/ready")
    assert response.status_code == 503
    assert response.json()["checks"] == {"dep": "fail"}


def test_docs_are_served_under_prefix() -> None:
    with make_client() as client:
        assert client.get("/api/test/docs").status_code == 200
        assert client.get("/api/test/openapi.json").status_code == 200


# --- consumer'ların yaşam döngüsü (Aşama 10) -------------------------------


class RecordingConsumer(BaseMessageConsumer):
    """Kafka'ya bağlanmadan create_app'in onu ne zaman başlattığını kaydeder."""

    def __init__(self, log: list[str]) -> None:
        super().__init__("recording", [])
        self.log = log

    async def start_consuming(self, bootstrap_servers: str) -> None:
        self.log.append("consumer started")

    async def stop(self) -> None:
        self.log.append("consumer stopped")


@requires_kafka
async def test_db_less_consumer_starts_after_hooks_and_stops_before_them() -> None:
    log: list[str] = []

    async def open_store(app) -> None:
        log.append("hook opened")

    async def close_store(app) -> None:
        log.append("hook closed")

    app = create_app(
        make_settings(KAFKA_BOOTSTRAP_SERVERS=KAFKA),  # DATABASE_URL yok
        consumers=[RecordingConsumer(log)],
        on_startup=[open_store],
        on_shutdown=[close_store],
    )
    async with app.router.lifespan_context(app):
        assert log == ["hook opened", "consumer started"]
    assert log == ["hook opened", "consumer started", "consumer stopped", "hook closed"]


@requires_kafka
async def test_postgres_consumer_without_database_fails_fast() -> None:
    app = create_app(
        make_settings(KAFKA_BOOTSTRAP_SERVERS=KAFKA), consumers=[MessageConsumer("needs-db", [])]
    )
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        async with app.router.lifespan_context(app):
            pass
