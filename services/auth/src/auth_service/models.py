"""Auth servisinin veritabanı modelleri. Aşama 4'te User modeli eklenecek."""

from fd_common import Base
from fd_common.messaging import OutboxMessage, ProcessedMessage  # metadata'ya kaydolsunlar

__all__ = ["Base", "OutboxMessage", "ProcessedMessage"]
