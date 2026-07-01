"""핸들러 통합 테스트 — 메시지 수신부터 TimescaleDB 적재까지 end-to-end.

FakeMessage(JSON bytes) -> 핸들러 -> 자체 session_factory 로 commit -> 검증 세션으로 조회.
핸들러 내 예외는 _NullProcess 가 전파하므로 잘못된 payload 는 그대로 raise (실 broker 는 nack -> DLQ).
"""

import pytest
from pydantic import ValidationError
from sqlalchemy import func, select

from assessment_engine_compact.consumer.handlers import (
    make_error_handler,
    make_inventory_handler,
    make_metrics_handler,
)
from assessment_engine_compact.db.models.server_error import ServerError
from assessment_engine_compact.db.models.server_inventory import ServerInventory
from assessment_engine_compact.db.models.server_metrics import ServerMetrics
from assessment_engine_compact.db.repositories.collect_repository import CollectRepository
from factories import FakeMessage, make_error, make_inventory, make_metrics, to_message


async def _count(session, model) -> int:
    return (await session.execute(select(func.count()).select_from(model))).scalar_one()


class TestInventoryHandler:
    async def test_stores_inventory(self, session_factory, clean_db):
        handler = make_inventory_handler(session_factory, CollectRepository)
        await handler(to_message(make_inventory()))
        assert await _count(clean_db, ServerInventory) == 1
        row = (await clean_db.execute(select(ServerInventory))).scalar_one()
        assert row.composite_id == "host-aaa"
        assert row.os_id == "rocky"

    async def test_reupsert_keeps_single_row(self, session_factory, clean_db):
        handler = make_inventory_handler(session_factory, CollectRepository)
        await handler(to_message(make_inventory(cpu_cores=4)))
        await handler(to_message(make_inventory(cpu_cores=32)))
        assert await _count(clean_db, ServerInventory) == 1
        row = (await clean_db.execute(select(ServerInventory))).scalar_one()
        assert row.cpu_cores == 32

    async def test_invalid_payload_raises(self, session_factory, clean_db):
        handler = make_inventory_handler(session_factory, CollectRepository)
        with pytest.raises(ValidationError):
            await handler(FakeMessage(b'{"message_type":"inventory"}'))  # 필수 필드 누락
        assert await _count(clean_db, ServerInventory) == 0


class TestMetricsHandler:
    async def test_stores_metrics_and_autoregisters(self, session_factory, clean_db):
        # inventory 없이 metrics 먼저 도착 -> placeholder auto-register + 시계열 적재.
        handler = make_metrics_handler(session_factory, CollectRepository)
        await handler(to_message(make_metrics()))
        assert await _count(clean_db, ServerInventory) == 1
        assert await _count(clean_db, ServerMetrics) == 1
        inv = (await clean_db.execute(select(ServerInventory))).scalar_one()
        assert inv.composite_id == "host-aaa"
        assert inv.os_id is None  # placeholder — 정적 정보 비어있음

    async def test_metrics_then_inventory_fills_static(self, session_factory, clean_db):
        # metrics auto-register 후 진짜 inventory 도착 -> 정적 정보 채워지고 server 1행 유지.
        m_handler = make_metrics_handler(session_factory, CollectRepository)
        i_handler = make_inventory_handler(session_factory, CollectRepository)
        await m_handler(to_message(make_metrics()))
        await i_handler(to_message(make_inventory(os_id="ubuntu", cpu_cores=8)))
        assert await _count(clean_db, ServerInventory) == 1
        inv = (await clean_db.execute(select(ServerInventory))).scalar_one()
        assert inv.os_id == "ubuntu"
        assert inv.cpu_cores == 8

    async def test_duplicate_metrics_idempotent(self, session_factory, clean_db):
        handler = make_metrics_handler(session_factory, CollectRepository)
        msg = to_message(make_metrics())
        await handler(msg)
        await handler(to_message(make_metrics()))  # 같은 collected_at, 같은 server
        # collected_at 동일 -> server_metrics 1행만 (ON CONFLICT DO NOTHING)
        assert await _count(clean_db, ServerMetrics) == 1

    async def test_invalid_payload_raises(self, session_factory, clean_db):
        handler = make_metrics_handler(session_factory, CollectRepository)
        with pytest.raises(ValidationError):
            await handler(FakeMessage(b"not json"))
        assert await _count(clean_db, ServerMetrics) == 0


class TestErrorHandler:
    async def test_stores_error(self, session_factory, clean_db):
        handler = make_error_handler(session_factory, CollectRepository)
        await handler(to_message(make_error()))
        assert await _count(clean_db, ServerError) == 1
        row = (await clean_db.execute(select(ServerError))).scalar_one()
        assert row.error_code == "COLLECT_FAIL"
        assert row.failed_component == "collect"

    async def test_duplicate_message_id_not_double_stored(self, session_factory, clean_db):
        handler = make_error_handler(session_factory, CollectRepository)
        e = make_error()
        await handler(to_message(e))
        await handler(to_message(e))  # 같은 message_id
        assert await _count(clean_db, ServerError) == 1

    async def test_error_stored_without_inventory(self, session_factory, clean_db):
        handler = make_error_handler(session_factory, CollectRepository)
        await handler(to_message(make_error(composite_id="ghost")))
        assert await _count(clean_db, ServerInventory) == 0
        assert await _count(clean_db, ServerError) == 1

    async def test_empty_error_message_accepted(self, session_factory, clean_db):
        handler = make_error_handler(session_factory, CollectRepository)
        await handler(to_message(make_error(error_message="")))
        row = (await clean_db.execute(select(ServerError))).scalar_one()
        assert row.error_message == ""

    async def test_invalid_payload_raises(self, session_factory, clean_db):
        handler = make_error_handler(session_factory, CollectRepository)
        with pytest.raises(ValidationError):
            await handler(FakeMessage(b'{"message_type":"error"}'))
        assert await _count(clean_db, ServerError) == 0
