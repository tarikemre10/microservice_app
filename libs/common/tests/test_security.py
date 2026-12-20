from fastapi import APIRouter, Depends
from fastapi.testclient import TestClient
from fd_common import BaseServiceSettings, create_app
from fd_common.security import CurrentUser, CurrentUserDep, Role, require_roles


def make_client() -> TestClient:
    router = APIRouter()

    @router.get("/me")
    async def me(user: CurrentUserDep) -> CurrentUser:
        return user

    @router.get("/kitchen")
    async def kitchen(
        user: CurrentUser = Depends(require_roles(Role.RESTAURANT)),  # noqa: B008
    ) -> CurrentUser:
        return user

    settings = BaseServiceSettings(SERVICE_NAME="test", API_PREFIX="/api/test")
    return TestClient(create_app(settings, routers=[router]))


def headers(role: str, user_id: str = "u1") -> dict[str, str]:
    return {"X-User-Id": user_id, "X-User-Role": role}


def test_anonymous_request_is_401() -> None:
    with make_client() as client:
        response = client.get("/api/test/me")
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_user_is_read_from_gateway_headers() -> None:
    with make_client() as client:
        response = client.get("/api/test/me", headers=headers("courier", "c-42"))
    assert response.status_code == 200
    assert response.json() == {"id": "c-42", "role": "courier"}


def test_unknown_role_is_401() -> None:
    with make_client() as client:
        assert client.get("/api/test/me", headers=headers("admin")).status_code == 401


def test_wrong_role_is_403_and_right_role_passes() -> None:
    with make_client() as client:
        assert client.get("/api/test/kitchen", headers=headers("customer")).status_code == 403
        assert client.get("/api/test/kitchen", headers=headers("restaurant")).status_code == 200
        assert client.get("/api/test/kitchen").status_code == 401


def test_openapi_has_oauth2_scheme_pointing_to_auth_login() -> None:
    with make_client() as client:
        schema = client.get("/api/test/openapi.json").json()
    flow = schema["components"]["securitySchemes"]["OAuth2PasswordBearer"]["flows"]["password"]
    assert flow["tokenUrl"] == "/api/auth/login"
