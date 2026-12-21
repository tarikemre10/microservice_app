from fd_common import BaseServiceSettings


class Settings(BaseServiceSettings):
    SERVICE_NAME: str = "order"
    API_PREFIX: str = "/api/orders"
    # Saga'nın bir komutun cevabını bekleyeceği en uzun süre (Aşama 12).
    SAGA_STEP_TIMEOUT_SECONDS: float = 30.0
    SAGA_TIMEOUT_CHECK_SECONDS: float = 5.0


settings = Settings()
