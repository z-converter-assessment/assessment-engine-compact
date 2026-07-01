"""CollectRepository 통합 테스트 — 실제 TimescaleDB 대상 적재/멱등성/auto-register.

collect_repo fixture 가 각 테스트 전후 6개 테이블 TRUNCATE. 테스트는 명시 commit 으로 영속화.
"""

from sqlalchemy import func, select

from assessment_engine_compact.consumer.mappers import (
    build_placeholder_inventory,
    to_error_create,
    to_inventory_create,
    to_metric_create,
)
from assessment_engine_compact.db.models.server_disk_io import ServerDiskIo
from assessment_engine_compact.db.models.server_error import ServerError
from assessment_engine_compact.db.models.server_inventory import ServerInventory
from assessment_engine_compact.db.models.server_metrics import ServerMetrics
from assessment_engine_compact.db.models.server_mount_usage import ServerMountUsage
from assessment_engine_compact.db.models.server_net_io import ServerNetIo
from factories import make_error, make_inventory, make_metrics


async def _commit(repo):
    await repo.session.commit()


class TestFindServerId:
    async def test_returns_none_when_absent(self, collect_repo):
        assert await collect_repo.find_server_id("nope") is None


class TestUpsertServer:
    async def test_insert_returns_id(self, collect_repo):
        sid = await collect_repo.upsert_server(to_inventory_create(make_inventory()))
        await _commit(collect_repo)
        assert isinstance(sid, int)
        assert await collect_repo.find_server_id("host-aaa") == sid

    async def test_upsert_same_composite_id_returns_same_id(self, collect_repo):
        sid1 = await collect_repo.upsert_server(to_inventory_create(make_inventory()))
        await _commit(collect_repo)
        sid2 = await collect_repo.upsert_server(to_inventory_create(make_inventory(hostname="renamed")))
        await _commit(collect_repo)
        assert sid1 == sid2

    async def test_do_update_overwrites_fields(self, collect_repo):
        await collect_repo.upsert_server(to_inventory_create(make_inventory(cpu_cores=4)))
        await _commit(collect_repo)
        await collect_repo.upsert_server(to_inventory_create(make_inventory(cpu_cores=16, hostname="web-02")))
        await _commit(collect_repo)
        row = (
            await collect_repo.session.execute(
                select(ServerInventory).where(ServerInventory.composite_id == "host-aaa")
            )
        ).scalar_one()
        assert row.cpu_cores == 16
        assert row.hostname == "web-02"

    async def test_single_row_after_repeated_upsert(self, collect_repo):
        for _ in range(3):
            await collect_repo.upsert_server(to_inventory_create(make_inventory()))
            await _commit(collect_repo)
        count = (await collect_repo.session.execute(select(func.count()).select_from(ServerInventory))).scalar_one()
        assert count == 1

    async def test_jsonb_and_array_persisted(self, collect_repo):
        await collect_repo.upsert_server(to_inventory_create(make_inventory()))
        await _commit(collect_repo)
        row = (
            await collect_repo.session.execute(
                select(ServerInventory).where(ServerInventory.composite_id == "host-aaa")
            )
        ).scalar_one()
        assert row.ip_internal == ["10.0.0.5/24"]
        assert row.disks[0]["name"] == "sda"
        assert row.services[0]["unit"] == "sshd.service"


class TestEnsureServerId:
    async def test_auto_register_when_absent(self, collect_repo):
        placeholder = build_placeholder_inventory(make_metrics())
        sid, auto = await collect_repo.ensure_server_id("host-aaa", placeholder)
        await _commit(collect_repo)
        assert auto is True
        assert isinstance(sid, int)

    async def test_returns_existing_without_register(self, collect_repo):
        existing = await collect_repo.upsert_server(to_inventory_create(make_inventory()))
        await _commit(collect_repo)
        placeholder = build_placeholder_inventory(make_metrics())
        sid, auto = await collect_repo.ensure_server_id("host-aaa", placeholder)
        await _commit(collect_repo)
        assert auto is False
        assert sid == existing

    async def test_placeholder_does_not_overwrite_real_inventory(self, collect_repo):
        # 진짜 inventory(OS/CPU 채워짐) 등록 후 placeholder ensure -> 정적 정보 보존돼야 함.
        await collect_repo.upsert_server(to_inventory_create(make_inventory(os_id="rocky", cpu_cores=8)))
        await _commit(collect_repo)
        placeholder = build_placeholder_inventory(make_metrics())  # os_id=None, cpu_cores=None
        await collect_repo.ensure_server_id("host-aaa", placeholder)
        await _commit(collect_repo)
        row = (
            await collect_repo.session.execute(
                select(ServerInventory).where(ServerInventory.composite_id == "host-aaa")
            )
        ).scalar_one()
        assert row.os_id == "rocky"
        assert row.cpu_cores == 8


class TestRecordMetrics:
    async def _server(self, collect_repo) -> int:
        sid = await collect_repo.upsert_server(to_inventory_create(make_inventory()))
        await _commit(collect_repo)
        return sid

    async def test_inserts_into_four_tables(self, collect_repo):
        sid = await self._server(collect_repo)
        result = await collect_repo.record_metrics(sid, to_metric_create(make_metrics()))
        await _commit(collect_repo)
        assert result.metrics == 1
        assert result.disk_io == 1
        assert result.net_io == 1
        assert result.mount_usage == 1

    async def test_empty_dimensions_skipped(self, collect_repo):
        sid = await self._server(collect_repo)
        result = await collect_repo.record_metrics(
            sid, to_metric_create(make_metrics(disk_io=[], net_io=[], mounts=[]))
        )
        await _commit(collect_repo)
        assert result.metrics == 1
        assert result.disk_io == 0
        assert result.net_io == 0
        assert result.mount_usage == 0

    async def test_idempotent_duplicate_is_noop(self, collect_repo):
        # 같은 (server_id, collected_at) 재전송 -> 두 번째는 ON CONFLICT DO NOTHING 으로 0 rows.
        sid = await self._server(collect_repo)
        dto = to_metric_create(make_metrics())
        first = await collect_repo.record_metrics(sid, dto)
        await _commit(collect_repo)
        second = await collect_repo.record_metrics(sid, dto)
        await _commit(collect_repo)
        assert first.metrics == 1
        assert second.metrics == 0
        # 실제 테이블에도 1행만
        count = (await collect_repo.session.execute(select(func.count()).select_from(ServerMetrics))).scalar_one()
        assert count == 1

    async def test_scalar_values_persisted(self, collect_repo):
        sid = await self._server(collect_repo)
        await collect_repo.record_metrics(sid, to_metric_create(make_metrics()))
        await _commit(collect_repo)
        row = (await collect_repo.session.execute(select(ServerMetrics))).scalar_one()
        assert row.cpu_user == 100
        assert row.load_1m == 0.5
        assert row.boot_time is not None

    async def test_nested_rows_carry_server_and_ts(self, collect_repo):
        sid = await self._server(collect_repo)
        await collect_repo.record_metrics(sid, to_metric_create(make_metrics()))
        await _commit(collect_repo)
        disk = (await collect_repo.session.execute(select(ServerDiskIo))).scalar_one()
        net = (await collect_repo.session.execute(select(ServerNetIo))).scalar_one()
        mount = (await collect_repo.session.execute(select(ServerMountUsage))).scalar_one()
        assert disk.server_id == sid and disk.device == "sda"
        assert net.server_id == sid and net.interface == "eth0"
        assert mount.server_id == sid and mount.mount == "/"

    async def test_different_timestamp_inserts_new_row(self, collect_repo):
        from datetime import timedelta

        sid = await self._server(collect_repo)
        m1 = make_metrics()
        m2 = make_metrics(collected_at=m1.collected_at + timedelta(seconds=10))
        await collect_repo.record_metrics(sid, to_metric_create(m1))
        await collect_repo.record_metrics(sid, to_metric_create(m2))
        await _commit(collect_repo)
        count = (await collect_repo.session.execute(select(func.count()).select_from(ServerMetrics))).scalar_one()
        assert count == 2


class TestRecordError:
    async def test_insert_returns_true(self, collect_repo):
        inserted = await collect_repo.record_error(to_error_create(make_error()))
        await _commit(collect_repo)
        assert inserted is True
        count = (await collect_repo.session.execute(select(func.count()).select_from(ServerError))).scalar_one()
        assert count == 1

    async def test_duplicate_message_id_returns_false(self, collect_repo):
        e = make_error()
        first = await collect_repo.record_error(to_error_create(e))
        await _commit(collect_repo)
        second = await collect_repo.record_error(to_error_create(e))  # 같은 message_id
        await _commit(collect_repo)
        assert first is True
        assert second is False
        count = (await collect_repo.session.execute(select(func.count()).select_from(ServerError))).scalar_one()
        assert count == 1

    async def test_stored_without_server_registration(self, collect_repo):
        # error 는 server_inventory 등록 없이도 적재 (composite_id 문자열만).
        await collect_repo.record_error(to_error_create(make_error(composite_id="ghost-host")))
        await _commit(collect_repo)
        row = (await collect_repo.session.execute(select(ServerError))).scalar_one()
        assert row.composite_id == "ghost-host"
        assert row.error_code == "COLLECT_FAIL"
        assert row.created_at is not None  # server_default now()

    async def test_distinct_message_ids_both_stored(self, collect_repo):
        await collect_repo.record_error(to_error_create(make_error()))
        await collect_repo.record_error(to_error_create(make_error()))  # 새 message_id (factory uuid4)
        await _commit(collect_repo)
        count = (await collect_repo.session.execute(select(func.count()).select_from(ServerError))).scalar_one()
        assert count == 2
