from logging.config import fileConfig

from alembic import context
from fd_common.alembic_env import run_migrations
from restaurant_service import models
from restaurant_service.config import settings

if context.config.config_file_name is not None:
    fileConfig(context.config.config_file_name)

run_migrations(models.Base.metadata, settings.DATABASE_URL)
