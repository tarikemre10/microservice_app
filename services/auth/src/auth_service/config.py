from fd_common import BaseServiceSettings


class Settings(BaseServiceSettings):
    SERVICE_NAME: str = "auth"
    API_PREFIX: str = "/api/auth"
    # Token'ları imzalayan gizli anahtar; yalnızca auth servisi bilir.
    JWT_SECRET: str
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 480


settings = Settings()
