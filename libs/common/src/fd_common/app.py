from collections.abc import AsyncIterator, Awaitable, Callable, Iterable
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI

from fd_common.config import BaseServiceSettings
from fd_common.context import set_service_name
from fd_common.db import Database
from fd_common.health import ReadinessCheck, health_router
from fd_common.logging import configure_logging
from fd_common.messaging.consumer import BaseMessageConsumer
from fd_common.messaging.kafka import create_producer, kafka_readiness
from fd_common.messaging.publisher import OutboxPublisher
from fd_common.metrics import metrics_router
from fd_common.middleware import CorrelationIdMiddleware
from fd_common.tracing import instrument_engine, setup_tracing, shutdown_tracing

Hook = Callable[[FastAPI], Awaitable[None]]


def consumers_alive(consumers: list[BaseMessageConsumer]):
    """Readiness: bir consumer'ın döngüsü çöktüyse servis mesaj işleyemez, hazır değildir."""

    async def check() -> None:
        dead = [c.group_id for c in consumers if not c.is_running]
        if dead:
            raise RuntimeError(f"consumer durdu: {', '.join(dead)}")

    return check


def create_app(
    settings: BaseServiceSettings,
    routers: Iterable[APIRouter] = (),
    consumers: Iterable[BaseMessageConsumer] = (),
    on_startup: Iterable[Hook] = (),
    on_shutdown: Iterable[Hook] = (),
    readiness_checks: dict[str, ReadinessCheck] | None = None,
) -> FastAPI:
    """Bir servisin FastAPI uygulamasını chassis ile birlikte kurar.

    Log, correlation id, izleme (OpenTelemetry), metrikler, health uçları, DB bağlantısı,
    Kafka producer, outbox publisher ve consumer'ların yaşam döngüsü burada bağlanır; servis
    yalnızca kendi router'larını, consumer'larını ve hook'larını verir.
    """
    configure_logging(settings.SERVICE_NAME, settings.LOG_LEVEL)
    set_service_name(settings.SERVICE_NAME)
    prefix = settings.API_PREFIX
    startup_hooks, shutdown_hooks = list(on_startup), list(on_shutdown)
    consumer_list = list(consumers)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.settings = settings
        app.state.readiness_checks = dict(readiness_checks or {})
        db = Database(settings.DATABASE_URL) if settings.DATABASE_URL else None
        app.state.db = db
        if db is not None:
            app.state.readiness_checks.setdefault("database", db.ping)
            instrument_engine(db.engine)

        # Servis hook'ları önce: consumer'ların ihtiyaç duyduğu bağlantılar (ör. Mongo) hazır olsun.
        for hook in startup_hooks:
            await hook(app)

        producer = publisher = None
        if settings.KAFKA_BOOTSTRAP_SERVERS:
            producer = await create_producer(settings.KAFKA_BOOTSTRAP_SERVERS)
            app.state.readiness_checks.setdefault("kafka", kafka_readiness(producer))
            if db is not None:
                publisher = OutboxPublisher(db, producer, settings.SERVICE_NAME)
                await publisher.start()
            for consumer in consumer_list:
                if consumer.needs_database:
                    if db is None:
                        raise RuntimeError(f"{consumer.group_id} consumer'ı DATABASE_URL ister")
                    consumer.attach_db(db)
                consumer.attach_producer(producer)
                await consumer.start_consuming(settings.KAFKA_BOOTSTRAP_SERVERS)
            if consumer_list:
                app.state.readiness_checks.setdefault("consumers", consumers_alive(consumer_list))
        app.state.producer = producer

        try:
            yield
        finally:
            if producer is not None:
                for consumer in consumer_list:
                    await consumer.stop()
                if publisher is not None:
                    await publisher.stop()
                await producer.stop()
            # Hook'lar açılışın tersi sırayla: consumer'lar durduktan sonra bağlantılar kapanır.
            for hook in reversed(shutdown_hooks):
                await hook(app)
            if db is not None:
                await db.dispose()
            shutdown_tracing()

    app = FastAPI(
        title=f"Food Delivery App – {settings.SERVICE_NAME} service",
        lifespan=lifespan,
        docs_url=f"{prefix}/docs",
        openapi_url=f"{prefix}/openapi.json",
        redoc_url=None,
    )
    app.add_middleware(CorrelationIdMiddleware)
    setup_tracing(app, settings)
    # /metrics önekin dışında: Traefik yalnızca API_PREFIX'i yönlendirir, dışarıya açılmaz.
    app.include_router(metrics_router())
    app.include_router(health_router(), prefix=prefix)
    for router in routers:
        app.include_router(router, prefix=prefix)
    return app
