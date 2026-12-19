import json
import logging

from fastapi import APIRouter
from fastapi.testclient import TestClient
from ftgo_common import BaseServiceSettings, create_app
from ftgo_common.context import request_id_var
from ftgo_common.logging import JsonFormatter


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
