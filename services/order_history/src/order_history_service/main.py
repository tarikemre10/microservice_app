from fd_common import create_app

from order_history_service.api import router
from order_history_service.config import settings
from order_history_service.mongo import close_mongo, open_mongo
from order_history_service.projections import consumer

app = create_app(
    settings,
    routers=[router],
    consumers=[consumer],
    on_startup=[open_mongo],
    on_shutdown=[close_mongo],
)
