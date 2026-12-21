from fd_common import BaseServiceSettings


class Settings(BaseServiceSettings):
    SERVICE_NAME: str = "order-history"
    API_PREFIX: str = "/api/order-history"
    MONGO_URL: str | None = None
    MONGO_DB: str = "order_history"


settings = Settings()
