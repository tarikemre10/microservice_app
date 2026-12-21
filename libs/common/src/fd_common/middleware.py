import logging
import re
import time
import uuid

from opentelemetry.instrumentation.fastapi import _get_route_details
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from fd_common.context import request_id_var
from fd_common.metrics import HTTP_DURATION, HTTP_REQUESTS

HEADER = b"x-request-id"
_VALID_ID = re.compile(r"^[A-Za-z0-9._-]{1,128}$")
logger = logging.getLogger("fd.request")


class CorrelationIdMiddleware:
    """Gelen X-Request-ID'yi kullanır ya da üretir; log'lara ve cevaba ekler, isteği loglar
    ve HTTP metriklerini (istek sayısı, süre) kaydeder.

    Saf ASGI middleware: contextvar endpoint ile aynı context'te kalır.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        incoming = dict(scope["headers"]).get(HEADER, b"").decode("latin-1")
        request_id = incoming if _VALID_ID.match(incoming) else uuid.uuid4().hex
        token = request_id_var.set(request_id)
        status = 500
        start = time.perf_counter()
        route = route_template(scope)

        async def send_with_header(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                message["headers"] = [
                    *message.get("headers", []),
                    (HEADER, request_id.encode("latin-1")),
                ]
            await send(message)

        try:
            await self.app(scope, receive, send_with_header)
        finally:
            path = scope["path"]
            duration = time.perf_counter() - start
            # Healthcheck'ler ve Prometheus kazımaları sürekli gelir: loglanmaz, sayılmaz.
            internal = "/health/" in path or path == "/metrics"
            if not internal:
                record_metrics(scope["method"], route, status, duration)
            level = logging.DEBUG if internal else logging.INFO
            logger.log(
                level,
                "%s %s %s",
                scope["method"],
                path,
                status,
                extra={
                    "method": scope["method"],
                    "path": path,
                    "status": status,
                    "duration_ms": round(duration * 1000, 2),
                },
            )
            request_id_var.reset(token)


def route_template(scope: Scope) -> str:
    """İsteğin eşleştiği route şablonu (ör. /api/orders/{order_id}).

    Etiket olarak gerçek yol değil şablon kullanılır; eşleşmeyen yollar tek etikette toplanır,
    yoksa her farklı id ya da rastgele URL Prometheus'ta yeni bir seri açar. Çözümleme
    OpenTelemetry'ninkiyle aynıdır: metrik etiketi ile span adı birbirini tutar.
    """
    return _get_route_details(scope) or "unmatched"


def record_metrics(method: str, route: str, status: int, duration: float) -> None:
    HTTP_REQUESTS.labels(method, route, str(status)).inc()
    HTTP_DURATION.labels(method, route).observe(duration)
