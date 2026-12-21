from fd_common import create_app

from order_service.api import router
from order_service.config import settings
from order_service.handlers import consumer

app = create_app(settings, routers=[router], consumers=[consumer])
