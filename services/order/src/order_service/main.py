from fastapi import FastAPI
from fd_common import create_app

from order_service.api import router
from order_service.config import settings
from order_service.handlers import consumer, kitchen_consumer
from order_service.saga import saga_manager
from order_service.saga.timeouts import SagaTimeoutWatcher


async def start_timeout_watcher(app: FastAPI) -> None:
    if app.state.db is None:
        return
    app.state.saga_timeouts = SagaTimeoutWatcher(
        app.state.db, saga_manager, interval=settings.SAGA_TIMEOUT_CHECK_SECONDS
    )
    await app.state.saga_timeouts.start()


async def stop_timeout_watcher(app: FastAPI) -> None:
    watcher = getattr(app.state, "saga_timeouts", None)
    if watcher is not None:
        await watcher.stop()


app = create_app(
    settings,
    routers=[router],
    consumers=[consumer, kitchen_consumer],
    on_startup=[start_timeout_watcher],
    on_shutdown=[stop_timeout_watcher],
)
