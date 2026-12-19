from ftgo_common import BaseServiceSettings


class Settings(BaseServiceSettings):
    SERVICE_NAME: str = "auth"
    API_PREFIX: str = "/api/auth"


settings = Settings()
