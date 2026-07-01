"""Inventory 메시지 핸들러 — server.inventory routing key."""

from collections.abc import Callable

from aio_pika.abc import AbstractIncomingMessage
from loguru import logger
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from assessment_engine_compact.consumer.handlers._common import MessageHandler, _db_retry
from assessment_engine_compact.consumer.mappers import to_inventory_create
from assessment_engine_compact.consumer.schemas import InventoryInput
from assessment_engine_compact.db.repositories.base_collect_repository import BaseCollectRepository


def make_inventory_handler(
    session_factory: async_sessionmaker[AsyncSession],
    repo_factory: Callable[[AsyncSession], BaseCollectRepository],
) -> MessageHandler:
    async def _handle(message: AbstractIncomingMessage) -> None:
        async with message.process(requeue=False):
            try:
                data = InventoryInput.model_validate_json(message.body)
            except ValidationError as e:
                logger.error("inventory parse error count={}", len(e.errors()))
                raise

            dto = to_inventory_create(data)

            async def upsert(repo: BaseCollectRepository) -> int:
                return await repo.upsert_server(dto)

            server_id = await _db_retry(session_factory, repo_factory, upsert)
            logger.info("inventory stored composite_id={} server_id={}", data.composite_id, server_id)

    return _handle
