"""FTGO microservice chassis (kitap: Microservice chassis deseni)."""

from ftgo_common.app import create_app
from ftgo_common.config import BaseServiceSettings
from ftgo_common.db import Base, get_session

__all__ = ["Base", "BaseServiceSettings", "create_app", "get_session"]
