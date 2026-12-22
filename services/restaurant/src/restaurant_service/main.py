from fastapi import FastAPI
from fd_common import create_app

from restaurant_service.api import router
from restaurant_service.cache import Cache
from restaurant_service.config import settings


async def open_cache(app: FastAPI) -> None:
    app.state.cache = Cache.from_url(settings.REDIS_URL, settings.CACHE_TTL_SECONDS)


async def close_cache(app: FastAPI) -> None:
    await app.state.cache.close()


# Redis is deliberately not a readiness check: the service works from the DB if the cache is down.
app = create_app(settings, routers=[router], on_startup=[open_cache], on_shutdown=[close_cache])
