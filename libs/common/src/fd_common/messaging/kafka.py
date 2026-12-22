from aiokafka import AIOKafkaProducer

from fd_common.health import ReadinessCheck


async def create_producer(bootstrap_servers: str) -> AIOKafkaProducer:
    """Producer that does not lose messages: all replicas acknowledge, retries are idempotent."""
    producer = AIOKafkaProducer(
        bootstrap_servers=bootstrap_servers,
        acks="all",
        enable_idempotence=True,
        linger_ms=5,
    )
    await producer.start()
    return producer


def kafka_readiness(producer: AIOKafkaProducer) -> ReadinessCheck:
    async def check() -> None:
        if not await producer.client.force_metadata_update():
            raise ConnectionError("Kafka metadata alınamadı")

    return check
