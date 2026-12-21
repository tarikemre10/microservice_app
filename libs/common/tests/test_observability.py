"""Aşama 11: dağıtık izleme (OpenTelemetry) ve Prometheus metrikleri.

Span'ler bellekteki bir exporter'a yazılır; ağ ve Jaeger gerekmez. OpenTelemetry'de global
sağlayıcı süreç başına bir kez ayarlanabildiği için tek sefer kurulup her testte temizlenir.
"""

import json
import logging
from collections.abc import Iterator
from unittest.mock import MagicMock

import pytest
from fastapi import APIRouter
from fastapi.testclient import TestClient
from fd_common import BaseServiceSettings, create_app, tracing
from fd_common.logging import JsonFormatter
from fd_common.messaging import BaseMessageConsumer, Envelope, MessageKind, publish_event
from fd_common.tracing import DropOrphanClientSpans, build_provider, tracer
from opentelemetry import trace
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.sdk.trace.sampling import Decision
from opentelemetry.trace import SpanKind, StatusCode
from prometheus_client import REGISTRY

EXPORTER = InMemorySpanExporter()
_PROVIDER = build_provider("test", SimpleSpanProcessor(EXPORTER))


@pytest.fixture(autouse=True)
def spans() -> Iterator[InMemorySpanExporter]:
    # set_tracer_provider ikinci kez çağrılırsa yok sayılır; tek sefer kurulur.
    if trace.get_tracer_provider() is not _PROVIDER:
        trace.set_tracer_provider(_PROVIDER)
    EXPORTER.clear()
    yield EXPORTER


def make_app():
    router = APIRouter()

    @router.get("/items/{item_id}")
    async def item(item_id: str) -> dict[str, str]:
        return {"id": item_id}

    settings = BaseServiceSettings(SERVICE_NAME="obs", API_PREFIX="/api/obs")
    return create_app(settings, routers=[router])


def sample(name: str, **labels: str) -> float:
    return REGISTRY.get_sample_value(name, labels) or 0.0


# --- HTTP -------------------------------------------------------------------


def test_http_request_creates_server_span_but_health_and_metrics_do_not(spans) -> None:
    client = TestClient(make_app())
    client.get("/api/obs/health/live")
    client.get("/metrics")
    assert spans.get_finished_spans() == ()

    client.get("/api/obs/items/42")
    (span,) = spans.get_finished_spans()
    assert span.kind is SpanKind.SERVER
    assert span.name == "GET /api/obs/items/{item_id}"
    assert span.resource.attributes["service.name"] == "test"


def test_incoming_traceparent_becomes_parent(spans) -> None:
    trace_id = "4bf92f3577b34da6a3ce929d0e0e4736"
    TestClient(make_app()).get(
        "/api/obs/items/1", headers={"traceparent": f"00-{trace_id}-00f067aa0ba902b7-01"}
    )
    (span,) = spans.get_finished_spans()
    assert format(span.context.trace_id, "032x") == trace_id
    assert format(span.parent.span_id, "016x") == "00f067aa0ba902b7"


# --- Kafka üzerinden yayılım ------------------------------------------------


def test_outbox_row_carries_traceparent_of_the_current_trace(spans) -> None:
    session = MagicMock()
    with tracer.start_as_current_span("request") as request_span:
        publish_event(session, "order.events", "OrderCreated", {"orderId": "o1"}, key="o1")
    headers = session.add.call_args.args[0].headers
    trace_id = format(request_span.get_span_context().trace_id, "032x")
    assert headers["traceparent"].split("-")[1] == trace_id

    producer = next(s for s in spans.get_finished_spans() if s.kind is SpanKind.PRODUCER)
    assert producer.name == "OrderCreated send"
    assert producer.parent.span_id == request_span.get_span_context().span_id
    assert headers["traceparent"].split("-")[2] == format(producer.context.span_id, "016x")


def test_message_published_outside_a_request_starts_its_own_trace(spans) -> None:
    session = MagicMock()
    publish_event(session, "order.events", "OrderCreated", {}, key="o1")
    (producer,) = spans.get_finished_spans()
    assert producer.parent is None
    traceparent = session.add.call_args.args[0].headers["traceparent"]
    assert traceparent.split("-")[1] == format(producer.context.trace_id, "032x")


class InlineConsumer(BaseMessageConsumer):
    """Veritabanı olmadan handler'ı doğrudan çalıştırır."""

    def __init__(self) -> None:
        super().__init__("inline", [], retry_backoff=0)

    async def _process(self, envelope, handler) -> bool:
        await handler(None, envelope)
        return True


def event(type_: str = "OrderCreated") -> Envelope:
    return Envelope(type=type_, kind=MessageKind.EVENT, source="order")


async def test_consumer_span_continues_the_publishers_trace(spans) -> None:
    session = MagicMock()
    with tracer.start_as_current_span("request"):
        publish_event(session, "order.events", "OrderCreated", {}, key="o1")
    headers = session.add.call_args.args[0].headers
    producer = next(s for s in spans.get_finished_spans() if s.kind is SpanKind.PRODUCER)

    consumer = InlineConsumer()
    downstream = MagicMock()

    @consumer.on("OrderCreated")
    async def on_created(_session, envelope) -> None:
        # Handler'ın gönderdiği mesaj da aynı trace'e bağlanır (saga zinciri).
        publish_event(downstream, "kitchen.events", "TicketCreated", {}, key="o1")

    assert await consumer.handle(event(), headers, topic="order.events")
    process = next(s for s in spans.get_finished_spans() if s.kind is SpanKind.CONSUMER)
    assert process.name == "OrderCreated process"
    assert process.context.trace_id == producer.context.trace_id
    assert process.parent.span_id == producer.context.span_id
    assert process.attributes["messaging.destination.name"] == "order.events"

    next_hop = downstream.add.call_args.args[0].headers["traceparent"]
    assert next_hop.split("-")[1] == format(producer.context.trace_id, "032x")


async def test_message_without_traceparent_starts_a_new_trace(spans) -> None:
    consumer = InlineConsumer()

    @consumer.on("OrderCreated")
    async def on_created(_session, envelope) -> None:
        pass

    assert await consumer.handle(event())
    (span,) = spans.get_finished_spans()
    assert span.kind is SpanKind.CONSUMER and span.parent is None


async def test_failed_message_marks_span_as_error_and_counts_failure(spans) -> None:
    consumer = InlineConsumer()

    @consumer.on("Boom")
    async def boom(_session, envelope) -> None:
        raise RuntimeError("x")

    before = sample("messages_processed_total", consumer="inline", type="Boom", result="failed")
    assert not await consumer.handle(event("Boom"))
    (span,) = spans.get_finished_spans()
    assert span.status.status_code is StatusCode.ERROR
    assert len(span.events) == consumer.max_attempts  # her denemenin hatası kayıtlı
    after = sample("messages_processed_total", consumer="inline", type="Boom", result="failed")
    assert after == before + 1


async def test_handled_message_is_counted() -> None:
    consumer = InlineConsumer()

    @consumer.on("Ok")
    async def ok(_session, envelope) -> None:
        pass

    before = sample("messages_processed_total", consumer="inline", type="Ok", result="ok")
    await consumer.handle(event("Ok"))
    assert sample("messages_processed_total", consumer="inline", type="Ok", result="ok") == (
        before + 1
    )


# --- örnekleme ----------------------------------------------------------------


def test_orphan_client_spans_are_dropped_but_kept_inside_a_trace(spans) -> None:
    sampler = DropOrphanClientSpans()
    assert sampler.should_sample(None, 1, "SELECT", SpanKind.CLIENT).decision is Decision.DROP
    assert sampler.should_sample(None, 1, "GET", SpanKind.SERVER).decision is not Decision.DROP

    with tracer.start_as_current_span("db poll", kind=SpanKind.CLIENT):
        pass
    assert spans.get_finished_spans() == ()
    with tracer.start_as_current_span("request"):
        with tracer.start_as_current_span("SELECT", kind=SpanKind.CLIENT):
            pass
    assert [s.name for s in spans.get_finished_spans()] == ["SELECT", "request"]


def test_setup_tracing_without_endpoint_installs_no_exporter() -> None:
    assert tracing._provider is None  # testlerde OTEL_EXPORTER_OTLP_ENDPOINT yok
    make_app()
    assert tracing._provider is None


# --- log ------------------------------------------------------------------------


def log_line() -> dict:
    record = logging.LogRecord("x", logging.INFO, __file__, 1, "hi", None, None)
    return json.loads(JsonFormatter("obs").format(record))


def test_log_line_has_trace_id_only_inside_a_span() -> None:
    assert "trace_id" not in log_line()
    with tracer.start_as_current_span("work") as span:
        line = log_line()
    assert line["trace_id"] == format(span.get_span_context().trace_id, "032x")
    assert line["span_id"] == format(span.get_span_context().span_id, "016x")


# --- Prometheus -----------------------------------------------------------------


def test_metrics_endpoint_counts_requests_by_route_template() -> None:
    client = TestClient(make_app())
    labels = {"method": "GET", "route": "/api/obs/items/{item_id}", "status": "200"}
    before = sample("http_requests_total", **labels)
    health_before = sample(
        "http_requests_total", method="GET", route="/api/obs/health/live", status="200"
    )

    client.get("/api/obs/items/1")
    client.get("/api/obs/items/2")
    client.get("/api/obs/health/live")
    client.get("/api/obs/nope")

    assert sample("http_requests_total", **labels) == before + 2
    assert (
        sample("http_requests_total", method="GET", route="/api/obs/health/live", status="200")
        == health_before
    )
    assert sample("http_requests_total", method="GET", route="unmatched", status="404") >= 1

    body = client.get("/metrics")
    assert body.status_code == 200
    assert 'route="/api/obs/items/{item_id}"' in body.text
    assert "http_request_duration_seconds_bucket" in body.text
