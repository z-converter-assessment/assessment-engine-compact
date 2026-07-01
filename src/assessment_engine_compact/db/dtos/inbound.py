from dataclasses import dataclass
from datetime import datetime


@dataclass
class ServerInventoryCreate:
    # message_id 는 컴팩트 범위에서 미사용 (멱등성은 DB 자연키로만) — DTO 미포함.
    composite_id: str
    machine_id: str | None
    hostname: str
    agent_version: str
    collected_at: datetime
    boot_time: datetime | None
    agent_started_at: datetime | None

    os_family: str | None  # "linux" | "windows"
    os_id: str | None
    os_version: str | None
    os_codename: str | None
    kernel_version: str | None
    cpu_cores: int | None
    cpu_model: str | None
    mem_total_kb: int | None
    swap_total_kb: int | None
    ip_internal: list[str]
    ip_external: list[str] | None
    mac_addresses: list[str]
    disks: list[dict]  # JSONB — [{name, size_bytes, type, major, minor}]
    mounts: list[dict]  # JSONB — [{mount, fstype, total_bytes, major, minor}]
    services: list[dict] | None  # JSONB — [{unit, sub}] | None (non-systemd host)
    listen_ports: list[dict]  # JSONB — [{proto, addr, port, uid, pid, comm}]


@dataclass
class ServerErrorCreate:
    # message_id 가 멱등 키 — 본 DTO 에 포함 (inventory/metrics 와 달리 ON CONFLICT 키로 직접 사용).
    message_id: str
    composite_id: str
    hostname: str
    agent_version: str
    os_family: str | None
    collected_at: datetime
    error_code: str
    error_message: str
    failed_component: str  # "collect" | "publish"
    retry_count: int | None
    first_failed_at: datetime | None
    recovered_at: datetime | None
    boot_time: datetime | None
    agent_started_at: datetime | None


@dataclass
class DiskIoEntry:
    device: str
    reads_completed: int | None
    writes_completed: int | None
    sectors_read: int | None
    sectors_written: int | None


@dataclass
class NetIoEntry:
    interface: str
    rx_bytes: int | None
    tx_bytes: int | None
    rx_packets: int | None
    tx_packets: int | None
    rx_errors: int | None
    tx_errors: int | None


@dataclass
class MountUsageEntry:
    mount: str
    total_bytes: int | None
    free_bytes: int | None
    avail_bytes: int | None
    major: int | None = None
    minor: int | None = None


# 시계열 3개 테이블의 nested 행 — record_metrics 가 server_id/시각 메타를 덧붙여 일괄 INSERT.
type TimeseriesEntry = DiskIoEntry | NetIoEntry | MountUsageEntry


@dataclass
class ServerMetricCreate:
    # composite_id 는 consumer 가 server_id 해석에 사용 — 본 DTO 미포함.
    collected_at: datetime
    boot_time: datetime | None
    agent_started_at: datetime | None

    cpu_user: int | None
    cpu_nice: int | None
    cpu_system: int | None
    cpu_idle: int | None
    cpu_iowait: int | None
    cpu_irq: int | None
    cpu_softirq: int | None
    cpu_steal: int | None

    mem_total_kb: int | None
    mem_free_kb: int | None
    mem_available_kb: int | None
    mem_buffers_kb: int | None
    mem_cached_kb: int | None
    swap_total_kb: int | None
    swap_free_kb: int | None

    load_1m: float | None
    load_5m: float | None
    load_15m: float | None

    disk_io: list[DiskIoEntry]
    mounts: list[MountUsageEntry]
    net_io: list[NetIoEntry]
