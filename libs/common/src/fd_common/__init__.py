"""Microservice chassis shared by all Food Delivery services."""

from fd_common.app import create_app
from fd_common.config import BaseServiceSettings
from fd_common.db import Base, get_session

__all__ = ["Base", "BaseServiceSettings", "create_app", "get_session"]
