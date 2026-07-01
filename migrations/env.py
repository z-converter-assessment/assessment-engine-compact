"""Alembic env — async engine + Base.metadata 연결.

DB URL 은 settings.database_url(asyncpg). alembic.ini 의 sqlalchemy.url 은 비워두고 런타임 주입.
모든 ORM 모델 import 의무 — 누락 시 Base.metadata 에서 빠져 autogenerate 가 drop 처리.
"""

import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from assessment_engine_compact.config import settings
from assessment_engine_compact.db.models import (  # noqa: F401  — Base.metadata 등록
    server_disk_io,
    server_error,
    server_inventory,
    server_metrics,
    server_mount_usage,
    server_net_io,
)
from assessment_engine_compact.db.models.base import Base

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

config.set_main_option("sqlalchemy.url", settings.database_url)

target_metadata = Base.metadata


def _include_object(object_, name, type_, reflected, compare_to) -> bool:
    """autogenerate 비교 시 TimescaleDB 내부 스키마 객체 제외."""
    if type_ == "table" and getattr(object_, "schema", None) in {
        "_timescaledb_internal",
        "_timescaledb_catalog",
        "_timescaledb_config",
        "timescaledb_information",
    }:
        return False
    return True


def run_migrations_offline() -> None:
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        include_object=_include_object,
    )
    with context.begin_transaction():
        context.run_migrations()


def _do_run_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        include_object=_include_object,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    async with connectable.connect() as connection:
        await connection.run_sync(_do_run_migrations)
    await connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
