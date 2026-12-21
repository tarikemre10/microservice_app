from fd_common import create_app

from kitchen_service.api import router
from kitchen_service.config import settings
from kitchen_service.handlers import consumer

app = create_app(settings, routers=[router], consumers=[consumer])
