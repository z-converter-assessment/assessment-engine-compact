"""에이전트 발행 메시지 입력 스키마 — inventory / metrics / error 3종.

원본 엔진 schemas 에서 task.result 를 제외한 컴팩트 버전. 계약 진화 정책: `extra=ignore` 라
에이전트가 새 필드를 추가해도 컨슈머는 통과·무시.
"""

from datetime import datetime
from ipaddress import ip_interface
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class MessageBase(BaseModel):
    model_config = ConfigDict(extra="ignore")

    composite_id: str = Field(min_length=1, max_length=64)
    # machine_id — raw machine-id, 표시 전용 (식별·라우팅은 composite_id).
    machine_id: str | None = Field(default=None, max_length=64)
    agent_version: str = Field(min_length=1, max_length=32)
    collected_at: datetime
    hostname: str = Field(min_length=1, max_length=255)
    message_id: UUID
    agent_started_at: datetime
    boot_time: datetime
    os_family: Literal["linux", "windows"] | None = None


# ---------------------------------------------------------------------------
# inventory
# ---------------------------------------------------------------------------


class DiskInfo(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    size_bytes: int | None = Field(default=None, ge=0)
    type: str | None = Field(default=None, max_length=32)
    major: int | None = Field(default=None, ge=0)
    minor: int | None = Field(default=None, ge=0)


class InventoryMountInfo(BaseModel):
    mount: str = Field(min_length=1, max_length=255)
    total_bytes: int | None = Field(default=None, ge=0)
    free_bytes: int | None = Field(default=None, ge=0)
    avail_bytes: int | None = Field(default=None, ge=0)
    fstype: str | None = Field(default=None, max_length=32)
    major: int | None = Field(default=None, ge=0)
    minor: int | None = Field(default=None, ge=0)


class InventoryServiceInfo(BaseModel):
    unit: str = Field(min_length=1, max_length=255)
    sub: str = Field(min_length=1, max_length=64)


class InventoryListenPortInfo(BaseModel):
    proto: Literal["tcp", "tcp6", "udp", "udp6"]
    addr: str = Field(min_length=1, max_length=64)
    port: int = Field(ge=1, le=65535)
    uid: int | None = Field(default=None, ge=0)  # Windows agent 는 POSIX uid 미존재 — nullable.
    pid: int | None = None
    comm: str | None = Field(default=None, max_length=64)


class InventoryInput(MessageBase):
    message_type: Literal["inventory"]

    os_id: str | None = Field(default=None, max_length=64)
    os_version: str | None = Field(default=None, max_length=64)
    os_codename: str | None = Field(default=None, max_length=64)
    kernel_version: str | None = Field(default=None, max_length=64)
    cpu_cores: int | None = Field(default=None, gt=0)
    cpu_model: str | None = Field(default=None, max_length=255)
    mem_total_kb: int | None = Field(default=None, ge=0)
    swap_total_kb: int | None = Field(default=None, ge=0)

    ip_internal: list[str] = Field(default_factory=list)
    ip_external: list[str] | None = None

    @field_validator("ip_internal", "ip_external", mode="before")
    @classmethod
    def validate_ip_list(cls, v: object) -> object:
        # ip_interface 는 bare IP 와 CIDR 둘 다 수용 — agent 가 CIDR 로 발행할 수 있음.
        if v is None:
            return v
        # ValueError 로 raise — pydantic 이 ValidationError 로 감싸 핸들러의 except ValidationError 가 잡음
        # (TypeError 는 전파돼 parse-error 로깅 분기를 건너뜀).
        if not isinstance(v, (list, tuple)):
            raise ValueError(f"expected list or tuple of IP strings, got {type(v).__name__}")
        for item in v:
            ip_interface(str(item))
        return v

    mac_addresses: list[str] = Field(default_factory=list)

    disks: list[DiskInfo] = Field(default_factory=list)
    mounts: list[InventoryMountInfo] = Field(default_factory=list)
    services: list[InventoryServiceInfo] | None = None
    listen_ports: list[InventoryListenPortInfo] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# metrics
# ---------------------------------------------------------------------------


class CpuStat(BaseModel):
    user: int = Field(ge=0)
    nice: int = Field(ge=0)
    system: int = Field(ge=0)
    idle: int = Field(ge=0)
    iowait: int = Field(ge=0)
    irq: int = Field(ge=0)
    softirq: int = Field(ge=0)
    steal: int = Field(ge=0)


class DiskIoInfo(BaseModel):
    device: str = Field(min_length=1, max_length=128)
    reads_completed: int | None = Field(default=None, ge=0)
    writes_completed: int | None = Field(default=None, ge=0)
    sectors_read: int | None = Field(default=None, ge=0)
    sectors_written: int | None = Field(default=None, ge=0)
    major: int | None = Field(default=None, ge=0)
    minor: int | None = Field(default=None, ge=0)


class MetricsMountInfo(BaseModel):
    mount: str = Field(min_length=1, max_length=255)
    total_bytes: int | None = Field(default=None, ge=0)
    free_bytes: int | None = Field(default=None, ge=0)
    avail_bytes: int | None = Field(default=None, ge=0)
    major: int | None = Field(default=None, ge=0)
    minor: int | None = Field(default=None, ge=0)


class NetIoInfo(BaseModel):
    interface: str = Field(min_length=1, max_length=256)
    rx_bytes: int | None = Field(default=None, ge=0)
    tx_bytes: int | None = Field(default=None, ge=0)
    rx_packets: int | None = Field(default=None, ge=0)
    tx_packets: int | None = Field(default=None, ge=0)
    rx_errors: int | None = Field(default=None, ge=0)
    tx_errors: int | None = Field(default=None, ge=0)


class MetricsInput(MessageBase):
    message_type: Literal["metrics"]

    cpu_stat: CpuStat | None = None
    mem_total_kb: int | None = Field(default=None, ge=0)
    mem_free_kb: int | None = Field(default=None, ge=0)
    mem_available_kb: int | None = Field(default=None, ge=0)
    mem_buffers_kb: int | None = Field(default=None, ge=0)
    mem_cached_kb: int | None = Field(default=None, ge=0)
    swap_total_kb: int | None = Field(default=None, ge=0)
    swap_free_kb: int | None = Field(default=None, ge=0)
    load_1m: float | None = Field(default=None, ge=0.0)
    load_5m: float | None = Field(default=None, ge=0.0)
    load_15m: float | None = Field(default=None, ge=0.0)

    disk_io: list[DiskIoInfo] = Field(default_factory=list)
    mounts: list[MetricsMountInfo] = Field(default_factory=list)
    net_io: list[NetIoInfo] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# error
# ---------------------------------------------------------------------------


class ErrorInput(MessageBase):
    message_type: Literal["error"]
    error_code: str = Field(min_length=1, max_length=64)
    # error_message — 빈 문자열 허용 (발행 측 NULL fallback 흡수, 로깅 단에서 fallback 표기).
    error_message: str
    failed_component: Literal["collect", "publish"]
    retry_count: int | None = Field(default=None, ge=0)
    first_failed_at: datetime | None = None
    recovered_at: datetime | None = None
