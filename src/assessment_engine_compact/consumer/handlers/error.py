"""Agent error 메시지 핸들러 — server.error routing key.

에이전트가 발행한 error 메시지(collect/publish 실패 보고)를 server_error 테이블에 적재하고 로깅한다.
inventory/metrics 와 동일 위상의 도메인 이벤트 — 다른 애플리케이션이 호스트별 에러 이력을 조회.
"""

from collections.abc import Callable

from aio_pika.abc import AbstractIncomingMessage
from loguru import logger
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from assessment_engine_compact.consumer.handlers._common import MessageHandler, _db_retry
from assessment_engine_compact.consumer.mappers import to_error_create
from assessment_engine_compact.consumer.schemas import ErrorInput
from assessment_engine_compact.db.repositories.base_collect_repository import BaseCollectRepository


def make_error_handler(
    session_factory: async_sessionmaker[AsyncSession],
    repo_factory: Callable[[AsyncSession], BaseCollectRepository],
) -> MessageHandler:
    async def _handle(message: AbstractIncomingMessage) -> None:
        async with message.process(requeue=False):
            try:
                data = ErrorInput.model_validate_json(message.body)
            except ValidationError as e:
                logger.error("error message parse error count={}", len(e.errors()))
                raise

            dto = to_error_create(data)

            async def save(repo: BaseCollectRepository) -> bool:
                return await repo.record_error(dto)

            inserted = await _db_retry(session_factory, repo_factory, save)
            if not inserted:
                logger.info("error duplicate skipped message_id={}", data.message_id)
                return

            logger.warning(
                "agent error stored composite_id={} component={} code={} msg={} "
                "retry_count={} first_failed_at={} recovered_at={}",
                data.composite_id,
                data.failed_component,
                data.error_code,
                data.error_message or "(empty)",
                data.retry_count,
                data.first_failed_at,
                data.recovered_at,
            )

    return _handle
