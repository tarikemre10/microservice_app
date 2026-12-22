"""Distributed tracing (OpenTelemetry -> OTLP -> Jaeger).

- HTTP: FastAPI instrumentation; the incoming `traceparent` (from Traefik) becomes the parent.
- Kafka: every outbox message gets a `traceparent` header (`inject_context`); the consumer
  extracts it (`extract_context`) and opens its span as a child. An order's HTTP request, saga
  commands/replies and events form a single trace.
- DB/Redis/Mongo calls appear under the request or message they belong to.

Without `OTEL_EXPORTER_OTLP_ENDPOINT` no exporter is installed: OpenTelemetry's default no-op
provider stays, so tests and local runs are unaffected.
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

# Healthchecks and Prometheus scrapes produce no traces (FastAPI instrumentation regex).
EXCLUDED_URLS = "/health/,/metrics"

_provider: TracerProvider | None = None


class DropOrphanClientSpans(Sampler):
    """Drops CLIENT spans without a parent (DB/Redis/Mongo calls).

    Background calls like the outbox publisher's 0.5s queries or readiness pings would otherwise
    fill Jaeger with thousands of single-span traces. Calls inside a request/message follow the
    parent's decision via ParentBased.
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
    """Called by create_app. The exporter is installed only if the endpoint is set (once per
    process).
    """
    global _provider
    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

    # Without a provider it is a no-op, so the app is always instrumented.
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
    """Redis and Mongo clients are installed only in the images of services that use them."""
    if find_spec("redis"):
        from opentelemetry.instrumentation.redis import RedisInstrumentor

        RedisInstrumentor().instrument()
    if find_spec("pymongo"):
        from opentelemetry.instrumentation.pymongo import PymongoInstrumentor

        PymongoInstrumentor().instrument()


def instrument_engine(engine: AsyncEngine) -> None:
    """Records SQL queries as spans (only when tracing is on)."""
    if _provider is None:
        return
    from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor

    SQLAlchemyInstrumentor().instrument(engine=engine.sync_engine)


def shutdown_tracing() -> None:
    """Flushes queued spans (on shutdown)."""
    if _provider is not None:
        _provider.force_flush(timeout_millis=3000)


def inject_context(headers: dict[str, str]) -> None:
    """Writes the active span context (W3C `traceparent`) into message headers."""
    propagate.inject(headers)


def extract_context(headers: Mapping[str, str]) -> Context:
    return propagate.extract(headers)
