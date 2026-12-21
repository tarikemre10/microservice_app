from fd_common import BaseServiceSettings


class Settings(BaseServiceSettings):
    SERVICE_NAME: str = "kitchen"
    API_PREFIX: str = "/api/kitchen"


settings = Settings()
