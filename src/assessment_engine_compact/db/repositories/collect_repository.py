from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from assessment_engine_compact.db.dtos.inbound import (
    ServerErrorCreate,
    ServerInventoryCreate,
    ServerMetricCreate,
    TimeseriesEntry,
)
from assessment_engine_compact.db.models.base import Base
from assessment_engine_compact.db.models.server_disk_io import ServerDiskIo
from assessment_engine_compact.db.models.server_error import ServerError
from assessment_engine_compact.db.models.server_inventory import ServerInventory
from assessment_engine_compact.db.models.server_metrics import ServerMetrics
from assessment_engine_compact.db.models.server_mount_usage import ServerMountUsage
from assessment_engine_compact.db.models.server_net_io import ServerNetIo
from assessment_engine_compact.db.repositories.base_collect_repository import (
    BaseCollectRepository,
    MetricInsertResult,
)


class CollectRepository(BaseCollectRepository):
    def __init__(self, session: AsyncSession):
        self.session = session

    # ─── server_inventory ──────────────────────────────────────────────────

    async def find_server_id(self, composite_id: str) -> int | None:
        result = await self.session.execute(
            select(ServerInventory.id).where(ServerInventory.composite_id == composite_id)
        )
        return result.scalar_one_or_none()

    @staticmethod
    def _inventory_row(data: ServerInventoryCreate) -> dict:
        return {
            "composite_id": data.composite_id,
            "machine_id": data.machine_id,
            "hostname": data.hostname,
            "agent_version": data.agent_version,
            "os_family": data.os_family,
            "os_id": data.os_id,
            "os_version": data.os_version,
            "os_codename": data.os_codename,
            "kernel_version": data.kernel_version,
            "cpu_cores": data.cpu_cores,
            "cpu_model": data.cpu_model,
            "mem_total_kb": data.mem_total_kb,
            "swap_total_kb": data.swap_total_kb,
            "boot_time": data.boot_time,
            "agent_started_at": data.agent_started_at,
            "ip_internal": data.ip_internal,
            "ip_external": data.ip_external,
            "mac_addresses": data.mac_addresses,
            "disks": data.disks,
            "mounts": data.mounts,
            "services": data.services,
            "listen_ports": data.listen_ports,
            "last_seen_at": data.collected_at,
        }

    async def upsert_server(self, data: ServerInventoryCreate) -> int:
        # composite_id UNIQUE 키 ON CONFLICT DO UPDATE. composite_id 는 set_ 제외 (자기 덮어쓰기 무의미).
        row = self._inventory_row(data)
        update_set = {k: v for k, v in row.items() if k != "composite_id"}
        stmt = (
            pg_insert(ServerInventory)
            .values(**row)
            .on_conflict_do_update(index_elements=["composite_id"], set_=update_set)
            .returning(ServerInventory.id)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one()

    async def ensure_server_id(
        self,
        composite_id: str,
        fallback: ServerInventoryCreate,
    ) -> tuple[int, bool]:
        # 1. 이미 등록 -> 그대로 사용 (placeholder upsert 금지 — 진짜 inventory 보호).
        server_id = await self.find_server_id(composite_id)
        if server_id is not None:
            return server_id, False

        # 2. placeholder INSERT. ON CONFLICT DO NOTHING — inventory 핸들러 동시 commit 시 보호.
        new_id = await self._insert_placeholder_server(fallback)
        if new_id is not None:
            return new_id, True

        # 3. 충돌 = 다른 핸들러가 방금 INSERT. 다시 find — 이번엔 보임.
        server_id = await self.find_server_id(composite_id)
        if server_id is None:
            raise RuntimeError(f"failed to ensure server_id for composite_id={composite_id} (race not resolved)")
        return server_id, False

    async def _insert_placeholder_server(self, data: ServerInventoryCreate) -> int | None:
        """placeholder 전용 INSERT. ON CONFLICT DO NOTHING — 이미 있으면 손대지 않고 None.

        DO UPDATE 가 아니라 DO NOTHING — 부팅 직후 inventory·metrics 가 거의 동시 도착할 때
        placeholder 가 진짜 inventory 의 OS/CPU/Memory 를 None 으로 덮어쓰는 race 방지.
        """
        stmt = (
            pg_insert(ServerInventory)
            .values(**self._inventory_row(data))
            .on_conflict_do_nothing(index_elements=["composite_id"])
            .returning(ServerInventory.id)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    # ─── 시계열 (record_metrics) ───────────────────────────────────────────

    async def record_metrics(
        self,
        server_id: int,
        data: ServerMetricCreate,
    ) -> MetricInsertResult:
        # 4개 테이블 모두 ON CONFLICT DO NOTHING — at-least-once 재전송이 자연키 UNIQUE 위반을
        # silent no-op (멱등성 단일 방어). boot_time/agent_started_at 은 4개 테이블에 동일 시점값.
        metrics_n = await self._insert_scalar_metrics(server_id, data)
        disk_io_n = await self._insert_timeseries(
            ServerDiskIo, ["server_id", "device", "collected_at"], server_id, data, data.disk_io
        )
        net_io_n = await self._insert_timeseries(
            ServerNetIo, ["server_id", "interface", "collected_at"], server_id, data, data.net_io
        )
        mount_n = await self._insert_timeseries(
            ServerMountUsage, ["server_id", "mount", "collected_at"], server_id, data, data.mounts
        )
        return MetricInsertResult(metrics=metrics_n, disk_io=disk_io_n, net_io=net_io_n, mount_usage=mount_n)

    # ─── server_error ──────────────────────────────────────────────────────

    async def record_error(self, data: ServerErrorCreate) -> bool:
        stmt = (
            pg_insert(ServerError)
            .values(
                message_id=data.message_id,
                composite_id=data.composite_id,
                hostname=data.hostname,
                agent_version=data.agent_version,
                os_family=data.os_family,
                collected_at=data.collected_at,
                error_code=data.error_code,
                error_message=data.error_message,
                failed_component=data.failed_component,
                retry_count=data.retry_count,
                first_failed_at=data.first_failed_at,
                recovered_at=data.recovered_at,
                boot_time=data.boot_time,
                agent_started_at=data.agent_started_at,
            )
            .on_conflict_do_nothing(index_elements=["message_id"])
        )
        result = await self.session.execute(stmt)
        return (result.rowcount or 0) > 0

    # ─── 시계열 (record_metrics) 내부 ──────────────────────────────────────

    async def _insert_scalar_metrics(self, server_id: int, data: ServerMetricCreate) -> int:
        stmt = (
            pg_insert(ServerMetrics)
            .values(
                server_id=server_id,
                collected_at=data.collected_at,
                cpu_user=data.cpu_user,
                cpu_nice=data.cpu_nice,
                cpu_system=data.cpu_system,
                cpu_idle=data.cpu_idle,
                cpu_iowait=data.cpu_iowait,
                cpu_irq=data.cpu_irq,
                cpu_softirq=data.cpu_softirq,
                cpu_steal=data.cpu_steal,
                mem_total_kb=data.mem_total_kb,
                mem_free_kb=data.mem_free_kb,
                mem_available_kb=data.mem_available_kb,
                mem_buffers_kb=data.mem_buffers_kb,
                mem_cached_kb=data.mem_cached_kb,
                swap_total_kb=data.swap_total_kb,
                swap_free_kb=data.swap_free_kb,
                load_1m=data.load_1m,
                load_5m=data.load_5m,
                load_15m=data.load_15m,
                boot_time=data.boot_time,
                agent_started_at=data.agent_started_at,
            )
            .on_conflict_do_nothing(index_elements=["server_id", "collected_at"])
        )
        result = await self.session.execute(stmt)
        return result.rowcount or 0

    async def _insert_timeseries(
        self,
        model: type[Base],
        conflict_cols: list[str],
        server_id: int,
        data: ServerMetricCreate,
        entries: list[TimeseriesEntry],
    ) -> int:
        """nested 시계열 행(disk_io/net_io/mount_usage) 일괄 INSERT.

        entry 는 flat dataclass — vars(e) 로 충분(asdict 의 재귀 deepcopy 회피). server_id/시각 메타를
        덧붙여 자연키 ON CONFLICT DO NOTHING. 빈 list 는 INSERT skip.
        """
        if not entries:
            return 0
        rows = [
            {
                "server_id": server_id,
                "collected_at": data.collected_at,
                "boot_time": data.boot_time,
                "agent_started_at": data.agent_started_at,
                **vars(e),
            }
            for e in entries
        ]
        stmt = pg_insert(model).values(rows).on_conflict_do_nothing(index_elements=conflict_cols)
        result = await self.session.execute(stmt)
        return result.rowcount or 0
