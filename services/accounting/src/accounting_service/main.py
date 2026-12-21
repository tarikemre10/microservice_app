from fd_common import create_app

from accounting_service.api import router
from accounting_service.config import settings
from accounting_service.handlers import consumer

app = create_app(settings, routers=[router], consumers=[consumer])
