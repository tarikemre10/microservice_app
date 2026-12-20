"""Restoran/menü okumaları için Redis cache (cache-aside).

Okuma: önce cache'e bakılır, yoksa DB'den okunup cache'e yazılır (TTL ile).
Yazma: DB commit'inden sonra ilgili anahtarlar silinir; bir sonraki okuma tazeyi getirir.
Cache bir hızlandırıcıdır, bağımlılık değildir: Redis hatası loglanır ve istek DB'den karşılanır.
"""

import json
import logging
from typing import Any, Protocol

from redis.asyncio import Redis

logger = logging.getLogger("restaurant.cache")

LIST_KEY = "restaurant:list"


def detail_key(restaurant_id: str) -> str:
    return f"restaurant:{restaurant_id}"


class RedisLike(Protocol):
    async def get(self, key: str) -> Any: ...
    async def set(self, key: str, value: str, ex: int | None = None) -> Any: ...
    async def delete(self, *keys: str) -> Any: ...


class Cache:
    def __init__(self, client: RedisLike | None, ttl_seconds: int = 300) -> None:
        self.client = client
        self.ttl = ttl_seconds

    @classmethod
    def from_url(cls, url: str | None, ttl_seconds: int) -> "Cache":
        if not url:
            return cls(None, ttl_seconds)
        # Kısa zaman aşımları: Redis yanıt vermezse istek uzun süre beklemesin.
        client = Redis.from_url(url, socket_timeout=0.5, socket_connect_timeout=0.5)
        return cls(client, ttl_seconds)

    async def get_json(self, key: str) -> Any | None:
        if self.client is None:
            return None
        try:
            raw = await self.client.get(key)
        except Exception as exc:  # noqa: BLE001 - cache hatası isteği bozmamalı
            logger.warning("cache get failed", extra={"key": key, "error": str(exc)})
            return None
        return json.loads(raw) if raw is not None else None

    async def set_json(self, key: str, value: Any) -> None:
        if self.client is None:
            return
        try:
            await self.client.set(key, json.dumps(value), ex=self.ttl)
        except Exception as exc:  # noqa: BLE001
            logger.warning("cache set failed", extra={"key": key, "error": str(exc)})

    async def invalidate(self, *keys: str) -> None:
        if self.client is None or not keys:
            return
        try:
            await self.client.delete(*keys)
        except Exception as exc:  # noqa: BLE001
            # Silinemeyen anahtar en geç TTL dolunca tazelenir.
            logger.warning("cache invalidate failed", extra={"keys": keys, "error": str(exc)})

    async def close(self) -> None:
        if isinstance(self.client, Redis):
            await self.client.aclose()
