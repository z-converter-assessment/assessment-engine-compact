"""순수 비동기 컨슈머 진입점 — RabbitMQ 3 큐(inventory·metrics·error) -> TimescaleDB 적재.

connect_robust -> exchange/queue 선언(DLX·TTL 포함) -> queue.consume 바인딩 -> 무한 대기.
Redis 의존 없음. 멱등성은 DB 자연키(ON CONFLICT)로 흡수.
"""

import asyncio
import signal
from dataclasses import dataclass

import aio_pika
from loguru import logger

from assessment_engine_compact.config import settings
from assessment_engine_compact.consumer.handlers import (
    MessageHandler,
    make_error_handler,
    make_inventory_handler,
    make_metrics_handler,
)
from assessment_engine_compact.db.repositories.collect_repository import CollectRepository
from assessment_engine_compact.db.session import AsyncSessionLocal, engine
from assessment_engine_compact.log_config import setup_logging

_EXCHANGE = settings.rabbitmq_exchange
_DLX = f"{_EXCHANGE}.dlx"

# 큐 정책 변경 시 broker 의 기존 큐 재선언이 PRECONDITION_FAILED — 큐 수동 삭제 필요.
# TTL/max-length 둘 중 먼저 도달 시 oldest -> DLX.
_METRICS_TTL_MS = 72 * 60 * 60 * 1000  # 72h
_METRICS_MAX_LEN = 1_000_000
_ERROR_TTL_MS = 300_000  # 5분


@dataclass
class _QueueBinding:
    queue_name: str
    routing_key: str
    handler: MessageHandler
    ttl_ms: int | None
    max_len: int | None

    def queue_arguments(self, dlx_name: str) -> dict[str, object]:
        """큐 선언 arguments — DLX 라우팅 + 선택적 TTL/max-length."""
        args: dict[str, object] = {
            "x-dead-letter-exchange": dlx_name,
            "x-dead-letter-routing-key": self.queue_name,
        }
        if self.ttl_ms is not None:
            args["x-message-ttl"] = self.ttl_ms
        if self.max_len is not None:
            args["x-max-length"] = self.max_len
        return args


async def main() -> None:
    setup_logging(settings.log_format)
    logger.info("consumer starting exchange={}", _EXCHANGE)

    bindings = [
        _QueueBinding(
            queue_name=settings.rabbitmq_routing_key_inventory,
            routing_key=settings.rabbitmq_routing_key_inventory,
            handler=make_inventory_handler(AsyncSessionLocal, CollectRepository),
            ttl_ms=None,
            max_len=None,
        ),
        _QueueBinding(
            queue_name=settings.rabbitmq_routing_key_metrics,
            routing_key=settings.rabbitmq_routing_key_metrics,
            handler=make_metrics_handler(AsyncSessionLocal, CollectRepository),
            ttl_ms=_METRICS_TTL_MS,
            max_len=_METRICS_MAX_LEN,
        ),
        _QueueBinding(
            queue_name=settings.rabbitmq_routing_key_error,
            routing_key=settings.rabbitmq_routing_key_error,
            handler=make_error_handler(AsyncSessionLocal, CollectRepository),
            ttl_ms=_ERROR_TTL_MS,
            max_len=None,
        ),
    ]

    # graceful shutdown — SIGINT/SIGTERM(docker stop) 수신 시 stop 세트 -> async with 정리 경로 진입.
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)

    conn = await aio_pika.connect_robust(settings.broker_url, timeout=10)
    try:
        async with conn, conn.channel() as channel:
            await channel.set_qos(prefetch_count=settings.rabbitmq_prefetch_count)

            exchanges: dict[str, aio_pika.abc.AbstractExchange] = {}
            for name in (_EXCHANGE, _DLX):
                exchanges[name] = await channel.declare_exchange(
                    name,
                    aio_pika.ExchangeType.DIRECT,
                    durable=True,
                )

            for b in bindings:
                dlq = await channel.declare_queue(f"{b.queue_name}.dead", durable=True)
                await dlq.bind(exchanges[_DLX], routing_key=b.queue_name)

                queue = await channel.declare_queue(
                    b.queue_name, durable=True, arguments=b.queue_arguments(_DLX)
                )
                await queue.bind(exchanges[_EXCHANGE], routing_key=b.routing_key)
                await queue.consume(b.handler)
                logger.info(
                    "consuming queue={} routing_key={} ttl_ms={} max_len={}",
                    b.queue_name,
                    b.routing_key,
                    b.ttl_ms,
                    b.max_len,
                )

            logger.info("consumer ready — waiting for messages")
            await stop.wait()
            logger.info("shutdown signal received — closing connection")
    finally:
        await engine.dispose()
