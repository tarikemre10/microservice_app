from fd_common import BaseServiceSettings


class Settings(BaseServiceSettings):
    SERVICE_NAME: str = "accounting"
    API_PREFIX: str = "/api/accounting"


settings = Settings()
