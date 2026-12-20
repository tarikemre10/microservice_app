from fd_common import create_app

from consumer_service.api import router
from consumer_service.config import settings
from consumer_service.handlers import consumer

app = create_app(settings, routers=[router], consumers=[consumer])
