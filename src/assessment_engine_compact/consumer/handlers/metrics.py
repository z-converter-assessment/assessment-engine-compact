"""Metrics 메시지 핸들러 — server.metrics routing key. 미등록 서버는 auto-register."""

from collections.abc import Callable

from aio_pika.abc import AbstractIncomingMessage
from loguru import logger
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from assessment_engine_compact.consumer.handlers._common import MessageHandler, _db_retry
from assessment_engine_compact.consumer.mappers import build_placeholder_inventory, to_metric_create
from assessment_engine_compact.consumer.schemas import MetricsInput
from assessment_engine_compact.db.repositories.base_collect_repository import BaseCollectRepository, MetricInsertResult


def make_metrics_handler(
    session_factory: async_sessionmaker[AsyncSession],
    repo_factory: Callable[[AsyncSession], BaseCollectRepository],
) -> MessageHandler:
    async def _handle(message: AbstractIncomingMessage) -> None:
        async with message.process(requeue=False):
            try:
                data = MetricsInput.model_validate_json(message.body)
            except ValidationError as e:
                logger.error("metrics parse error count={}", len(e.errors()))
                raise

            dto = to_metric_create(data)
            placeholder = build_placeholder_inventory(data)

            async def save(repo: BaseCollectRepository) -> tuple[int, bool, MetricInsertResult]:
                # ensure_server_id 가 find->placeholder INSERT 캡슐화. find 성공 시 placeholder 미사용.
                server_id, auto_registered = await repo.ensure_server_id(data.composite_id, placeholder)
                result = await repo.record_metrics(server_id, dto)
                return server_id, auto_registered, result

            server_id, auto_registered, insert_result = await _db_retry(session_factory, repo_factory, save)

            if auto_registered:
                logger.info(
                    "auto-registered server from metrics composite_id={} hostname={} "
                    "(정적 정보는 다음 inventory 도착 시 채워짐)",
                    data.composite_id,
                    data.hostname,
                )

            logger.debug(
                "metrics stored composite_id={} server_id={} rows metrics={} disk_io={} net_io={} mount_usage={}",
                data.composite_id,
                server_id,
                insert_result.metrics,
                insert_result.disk_io,
                insert_result.net_io,
                insert_result.mount_usage,
            )

    return _handle
