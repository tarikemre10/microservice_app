from fd_common import BaseServiceSettings


class Settings(BaseServiceSettings):
    SERVICE_NAME: str = "delivery"
    API_PREFIX: str = "/api/delivery"


settings = Settings()
