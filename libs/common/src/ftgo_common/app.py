from collections.abc import AsyncIterator, Awaitable, Callable, Iterable
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI

from ftgo_common.config import BaseServiceSettings
from ftgo_common.db import Database
from ftgo_common.health import ReadinessCheck, health_router
from ftgo_common.logging import configure_logging
from ftgo_common.middleware import CorrelationIdMiddleware

Hook = Callable[[FastAPI], Awaitable[None]]


def create_app(
    settings: BaseServiceSettings,
    routers: Iterable[APIRouter] = (),
    on_startup: Iterable[Hook] = (),
    on_shutdown: Iterable[Hook] = (),
    readiness_checks: dict[str, ReadinessCheck] | None = None,
) -> FastAPI:
    """Bir servisin FastAPI uygulamasını chassis ile birlikte kurar.

    Log, correlation id, health uçları, DB bağlantısı ve yaşam döngüsü burada bağlanır;
    servis yalnızca kendi router'larını ve hook'larını verir.
    """
    configure_logging(settings.SERVICE_NAME, settings.LOG_LEVEL)
    prefix = settings.API_PREFIX
    startup_hooks, shutdown_hooks = list(on_startup), list(on_shutdown)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.settings = settings
        app.state.readiness_checks = dict(readiness_checks or {})
        db = Database(settings.DATABASE_URL) if settings.DATABASE_URL else None
        app.state.db = db
        if db is not None:
            app.state.readiness_checks.setdefault("database", db.ping)
        for hook in startup_hooks:
            await hook(app)
        try:
            yield
        finally:
            for hook in reversed(shutdown_hooks):
                await hook(app)
            if db is not None:
                await db.dispose()

    app = FastAPI(
        title=f"FTGO {settings.SERVICE_NAME} service",
        lifespan=lifespan,
        docs_url=f"{prefix}/docs",
        openapi_url=f"{prefix}/openapi.json",
        redoc_url=None,
    )
    app.add_middleware(CorrelationIdMiddleware)
    app.include_router(health_router(), prefix=prefix)
    for router in routers:
        app.include_router(router, prefix=prefix)
    return app
