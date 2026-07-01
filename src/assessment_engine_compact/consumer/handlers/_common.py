"""Consumer 핸들러 공통 helper — DB 재시도만.

원본 엔진 _common 에서 Redis 기반 멱등성·시계 invariant·agent 재시작 추적을 제거한 컴팩트 버전.
멱등성은 DB 자연키(ON CONFLICT)로 흡수하므로 본 모듈은 트랜잭션 재시도 한 가지만 담당.
"""

import asyncio
from collections.abc import Callable, Coroutine
from typing import Any

from aio_pika.abc import AbstractIncomingMessage
from loguru import logger
from sqlalchemy.exc import DBAPIError, IntegrityError, OperationalError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from assessment_engine_compact.db.repositories.base_collect_repository import BaseCollectRepository

# aio-pika queue.consume 에 바인딩되는 핸들러 시그니처 — 3 핸들러 팩토리·main 바인딩 공통 단일 진실.
type MessageHandler = Callable[[AbstractIncomingMessage], Coroutine[Any, Any, None]]

# 일시 장애(connection·deadlock)만 retry, 영구 장애(IntegrityError = UNIQUE/FK 위반)는 즉시 raise.
_RETRYABLE_DB_EXC = (OperationalError, DBAPIError)


def _format_db_err(e: DBAPIError) -> str:
    """DB 예외에서 SQL·param·connection string 제외한 진단 메타만 추출."""
    sa_cls = type(e).__name__
    orig = getattr(e, "orig", None)
    if orig is None:
        return f"sa={sa_cls}"
    orig_cls = type(orig).__name__
    sqlstate = getattr(orig, "sqlstate", None)
    if sqlstate:
        return f"sa={sa_cls} orig={orig_cls} sqlstate={sqlstate}"
    return f"sa={sa_cls} orig={orig_cls}"


async def _db_retry[T](
    session_factory: async_sessionmaker[AsyncSession],
    repo_factory: Callable[[AsyncSession], BaseCollectRepository],
    fn: Callable[[BaseCollectRepository], Coroutine[Any, Any, T]],
) -> T:
    for attempt in range(3):
        try:
            async with session_factory() as session:
                result = await fn(repo_factory(session))
                await session.commit()
            return result
        except IntegrityError as e:
            # 영구 장애 — 즉시 raise -> 핸들러 nack -> DLQ.
            logger.error("db integrity error (non-retryable) {}", _format_db_err(e))
            raise
        except _RETRYABLE_DB_EXC as e:
            if attempt == 2:
                logger.error("db error after 3 attempts {}", _format_db_err(e))
                raise
            logger.warning("db error attempt={} {}", attempt + 1, _format_db_err(e))
            await asyncio.sleep(5 ** (attempt + 1))
    raise RuntimeError("unreachable")  # for 루프는 return 또는 raise 로만 빠져나감
