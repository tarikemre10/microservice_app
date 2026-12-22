"""Prometheus metrics. Each service exposes `/metrics` at the root (not through the gateway;
Prometheus scrapes the internal network). Labels use route templates, not paths, to keep
cardinality low.
"""

from fastapi import APIRouter, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

HTTP_REQUESTS = Counter(
    "http_requests_total", "Tamamlanan HTTP istekleri", ["method", "route", "status"]
)
HTTP_DURATION = Histogram(
    "http_request_duration_seconds",
    "HTTP istek süresi",
    ["method", "route"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5),
)
MESSAGES_PROCESSED = Counter(
    "messages_processed_total",
    "Consumer'ın işlediği Kafka mesajları (ok / duplicate / dead_lettered / failed)",
    ["consumer", "type", "result"],
)
MESSAGE_RETRIES = Counter(
    "message_retries_total",
    "Handler yeniden denemeleri (transient: bağımlılık bekleniyor, permanent: kalıcı hata)",
    ["consumer", "kind"],
)
OUTBOX_PUBLISHED = Counter(
    "outbox_published_total", "Outbox'tan Kafka'ya gönderilen mesajlar", ["topic"]
)


def metrics_router() -> APIRouter:
    router = APIRouter()

    @router.get("/metrics", include_in_schema=False)
    async def metrics() -> Response:
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return router
