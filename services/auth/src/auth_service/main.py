from fd_common import create_app

from auth_service.api import router
from auth_service.config import settings

app = create_app(settings, routers=[router])
