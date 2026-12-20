from fd_common import BaseServiceSettings


class Settings(BaseServiceSettings):
    SERVICE_NAME: str = "restaurant"
    API_PREFIX: str = "/api/restaurants"
    REDIS_URL: str | None = None
    CACHE_TTL_SECONDS: int = 300


settings = Settings()
