from fd_common import create_app

from delivery_service.api import router
from delivery_service.config import settings
from delivery_service.handlers import consumer

app = create_app(settings, routers=[router], consumers=[consumer])
