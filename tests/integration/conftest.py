"""integration fixture — collect_repo + 테이블 격리(TRUNCATE).

repository 테스트는 ON CONFLICT 멱등성·auto-register 등 명시 commit 흐름이라 rollback 격리로는 부족.
각 테스트 전후로 6개 테이블을 TRUNCATE 해 누적 commit 데이터를 차단한다.
"""

import pytest_asyncio
from sqlalchemy import text

from assessment_engine_compact.db.repositories.collect_repository import CollectRepository

_ALL_TABLES = (
    "server_metrics",
    "server_disk_io",
    "server_net_io",
    "server_mount_usage",
    "server_error",
    "server_inventory",
)


async def _truncate(session) -> None:
    await session.execute(text(f"TRUNCATE {', '.join(_ALL_TABLES)} RESTART IDENTITY CASCADE"))
    await session.commit()


@pytest_asyncio.fixture
async def collect_repo(db_session) -> CollectRepository:
    await _truncate(db_session)
    yield CollectRepository(db_session)
    await _truncate(db_session)


@pytest_asyncio.fixture
async def clean_db(db_session):
    """핸들러 통합용 — 전후 TRUNCATE 후 검증용 세션 yield (핸들러는 자체 session_factory 로 commit)."""
    await _truncate(db_session)
    yield db_session
    await _truncate(db_session)
