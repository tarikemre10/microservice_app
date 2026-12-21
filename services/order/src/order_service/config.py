from fd_common import BaseServiceSettings


class Settings(BaseServiceSettings):
    SERVICE_NAME: str = "order"
    API_PREFIX: str = "/api/orders"


settings = Settings()
