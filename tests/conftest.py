"""세션 전체 1회 spawn 하는 TimescaleDB 컨테이너 + async engine.

fixture 계층:
- session scope: 컨테이너 + Alembic migration(upgrade head) + engine — 한 번 띄우고 공유
- function scope: db_session — 각 테스트 격리

schema 는 alembic upgrade head 로 적용 (운영과 동일 경로). TimescaleDB extension·hypertable 포함.
session-scope async fixture 를 위해 pyproject 의 asyncio_default_fixture_loop_scope="session" 필수.

단위 테스트(tests/unit)는 컨테이너가 필요 없다 — engine fixture 를 요청하지 않으면 spawn 도 안 됨.
"""

import subprocess
import sys
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from testcontainers.postgres import PostgresContainer

_REPO_ROOT = Path(__file__).parent.parent


@pytest.fixture(scope="session")
def _postgres_container() -> PostgresContainer:
    container = PostgresContainer(
        image="timescale/timescaledb-ha:pg16",
        username="test",
        password="test",
        dbname="assessment_test",
        driver=None,
    )
    with container as pg:
        yield pg


@pytest_asyncio.fixture(scope="session")
async def engine(_postgres_container: PostgresContainer) -> AsyncIterator[AsyncEngine]:
    host = _postgres_container.get_container_host_ip()
    port = _postgres_container.get_exposed_port(5432)
    async_url = f"postgresql+asyncpg://test:test@{host}:{port}/assessment_test"

    # alembic upgrade head — subprocess(같은 인터프리터)로 호출. config 가 POSTGRES_* env 로 URL 합성.
    env = {
        "PATH": "/usr/bin:/bin",
        "POSTGRES_HOST": host,
        "POSTGRES_PORT": str(port),
        "POSTGRES_USER": "test",
        "POSTGRES_PASSWORD": "test",
        "POSTGRES_DB": "assessment_test",
        "APP_ENV": "dev",
    }
    subprocess.run(
        [sys.executable, "-m", "alembic", "-c", str(_REPO_ROOT / "alembic.ini"), "upgrade", "head"],
        env=env,
        cwd=str(_REPO_ROOT),
        check=True,
        capture_output=True,
    )

    eng = create_async_engine(async_url, echo=False, future=True)
    yield eng
    await eng.dispose()


@pytest_asyncio.fixture
async def session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """function-scope sessionmaker — 핸들러에 주입할 factory (handler 는 자체 세션을 연다)."""
    return async_sessionmaker(engine, expire_on_commit=False)


@pytest_asyncio.fixture
async def db_session(session_factory: async_sessionmaker[AsyncSession]) -> AsyncIterator:
    """function-scope 단일 세션. 테스트가 명시 commit 하므로 사용 끝에 close 만."""
    async with session_factory() as session:
        yield session
