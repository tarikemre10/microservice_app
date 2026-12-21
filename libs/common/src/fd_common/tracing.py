"""Dağıtık izleme (OpenTelemetry → OTLP → Jaeger).

- HTTP: FastAPI enstrümantasyonu; gelen `traceparent` (Traefik'ten) ebeveyn olur.
- Kafka: outbox'a yazılan her mesajın header'ına `traceparent` eklenir (`inject_context`);
  consumer bu bağlamı çıkarıp (`extract_context`) kendi span'ini onun çocuğu olarak açar.
  Böylece bir siparişin HTTP isteği, saga komutları/cevapları ve event'leri tek trace olur.
- DB/Redis/Mongo çağrıları, içinde bulundukları isteğin ya da mesajın altına girer.

`OTEL_EXPORTER_OTLP_ENDPOINT` ayarlı değilse hiçbir exporter kurulmaz: OpenTelemetry'nin
varsayılan no-op sağlayıcısı kalır, testler ve yerel çalıştırma etkilenmez.
"""

import logging
from collections.abc import Mapping, Sequence
from importlib.util import find_spec

from fastapi import FastAPI
from opentelemetry import propagate, trace
from opentelemetry.context import Context
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import SpanProcessor, TracerProvider
from opentelemetry.sdk.trace.sampling import (
    ALWAYS_ON,
    Decision,
    ParentBased,
    Sampler,
    SamplingResult,
)
from opentelemetry.trace import Link, SpanKind
from opentelemetry.util.types import Attributes
from sqlalchemy.ext.asyncio import AsyncEngine

from fd_common.config import BaseServiceSettings

logger = logging.getLogger("fd.tracing")
tracer = trace.get_tracer("fd_common")

# Healthcheck'ler ve Prometheus kazımaları trace üretmesin (FastAPI enstrümantasyonu regex'i).
EXCLUDED_URLS = "/health/,/metrics"

_provider: TracerProvider | None = None


class DropOrphanClientSpans(Sampler):
    """Ebeveyni olmayan CLIENT span'lerini (DB/Redis/Mongo çağrıları) atar.

    Outbox publisher'ın 0,5 sn'lik sorguları, readiness ping'leri gibi bir isteğe ya da
    mesaja ait olmayan arka plan çağrıları Jaeger'ı binlerce tek span'lik trace ile doldurmasın.
    Bir isteğin/mesajın içindeki çağrılar ParentBased sayesinde ebeveynin kararını izler.
    """

    def should_sample(
        self,
        parent_context: Context | None,
        trace_id: int,
        name: str,
        kind: SpanKind | None = None,
        attributes: Attributes = None,
        links: Sequence[Link] | None = None,
    ) -> SamplingResult:
        if kind is SpanKind.CLIENT:
            return SamplingResult(Decision.DROP)
        return ALWAYS_ON.should_sample(parent_context, trace_id, name, kind, attributes, links)

    def get_description(self) -> str:
        return "DropOrphanClientSpans"


def build_provider(service_name: str, processor: SpanProcessor) -> TracerProvider:
    provider = TracerProvider(
        resource=Resource.create({"service.name": service_name}),
        sampler=ParentBased(root=DropOrphanClientSpans()),
    )
    provider.add_span_processor(processor)
    return provider


def setup_tracing(app: FastAPI, settings: BaseServiceSettings) -> None:
    """create_app çağırır. Exporter yalnızca endpoint ayarlıysa kurulur (süreç başına bir kez)."""
    global _provider
    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

    # Sağlayıcı yoksa no-op çalışır; bu yüzden uygulama her durumda enstrümante edilir.
    FastAPIInstrumentor.instrument_app(
        app, excluded_urls=EXCLUDED_URLS, exclude_spans=["receive", "send"]
    )

    if not settings.OTEL_EXPORTER_OTLP_ENDPOINT or _provider is not None:
        return
    from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    exporter = OTLPSpanExporter(endpoint=settings.OTEL_EXPORTER_OTLP_ENDPOINT, insecure=True)
    _provider = build_provider(settings.SERVICE_NAME, BatchSpanProcessor(exporter))
    trace.set_tracer_provider(_provider)
    _instrument_optional_clients()
    logger.info("tracing enabled", extra={"otlp_endpoint": settings.OTEL_EXPORTER_OTLP_ENDPOINT})


def _instrument_optional_clients() -> None:
    """Redis ve Mongo istemcileri yalnızca onları kullanan servisin imajında kuruludur."""
    if find_spec("redis"):
        from opentelemetry.instrumentation.redis import RedisInstrumentor

        RedisInstrumentor().instrument()
    if find_spec("pymongo"):
        from opentelemetry.instrumentation.pymongo import PymongoInstrumentor

        PymongoInstrumentor().instrument()


def instrument_engine(engine: AsyncEngine) -> None:
    """SQL sorgularını span olarak kaydeder (yalnızca izleme açıksa)."""
    if _provider is None:
        return
    from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor

    SQLAlchemyInstrumentor().instrument(engine=engine.sync_engine)


def shutdown_tracing() -> None:
    """Kuyruktaki span'leri gönderir (servis kapanırken)."""
    if _provider is not None:
        _provider.force_flush(timeout_millis=3000)


def inject_context(headers: dict[str, str]) -> None:
    """Aktif span bağlamını (W3C `traceparent`) mesaj header'larına yazar."""
    propagate.inject(headers)


def extract_context(headers: Mapping[str, str]) -> Context:
    return propagate.extract(headers)
