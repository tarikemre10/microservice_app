"""Food Delivery App microservice chassis (kitap: Microservice chassis deseni)."""

from fd_common.app import create_app
from fd_common.config import BaseServiceSettings
from fd_common.db import Base, get_session

__all__ = ["Base", "BaseServiceSettings", "create_app", "get_session"]
