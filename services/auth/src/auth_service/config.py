from fd_common import BaseServiceSettings


class Settings(BaseServiceSettings):
    SERVICE_NAME: str = "auth"
    API_PREFIX: str = "/api/auth"
    # Secret key that signs tokens; known only to the auth service.
    JWT_SECRET: str
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 480


settings = Settings()
