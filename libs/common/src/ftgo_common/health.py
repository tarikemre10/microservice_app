import logging
from collections.abc import Awaitable, Callable

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

# İsim -> hata fırlatırsa "hazır değil" sayılan async kontrol.
ReadinessCheck = Callable[[], Awaitable[None]]
logger = logging.getLogger("ftgo.health")


def health_router() -> APIRouter:
    router = APIRouter(prefix="/health", tags=["health"])

    @router.get("/live")
    async def live() -> dict[str, str]:
        """Süreç ayakta mı?"""
        return {"status": "ok"}

    @router.get("/ready")
    async def ready(request: Request) -> JSONResponse:
        """Servis istek almaya hazır mı? (DB ve diğer bağımlılıklar)"""
        checks: dict[str, ReadinessCheck] = request.app.state.readiness_checks
        results: dict[str, str] = {}
        healthy = True
        for name, check in checks.items():
            try:
                await check()
                results[name] = "ok"
            except Exception as exc:  # noqa: BLE001 - her hata "hazır değil" demek
                healthy = False
                results[name] = "fail"
                logger.warning("readiness check failed", extra={"check": name, "error": str(exc)})
        return JSONResponse(
            {"status": "ok" if healthy else "fail", "checks": results},
            status_code=200 if healthy else 503,
        )

    return router
