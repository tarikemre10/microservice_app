from fd_common import BaseServiceSettings


class Settings(BaseServiceSettings):
    SERVICE_NAME: str = "consumer"
    API_PREFIX: str = "/api/consumers"


settings = Settings()
