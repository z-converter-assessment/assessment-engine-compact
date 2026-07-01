"""테스트용 메시지/입력 빌더.

유효한 기본값을 주고 override 만 받는 형태 — 각 테스트는 검증 대상 필드만 바꾼다.
시각은 고정값(deterministic) 사용해 단언을 안정화한다.
"""

import uuid
from datetime import UTC, datetime

from pydantic import BaseModel

from assessment_engine_compact.consumer.schemas import ErrorInput, InventoryInput, MetricsInput


class _NullProcess:
    """aio_pika message.process() 대역 — 예외를 그대로 전파 (실 broker 는 nack -> DLQ)."""

    async def __aenter__(self):
        return None

    async def __aexit__(self, *exc):
        return False  # 예외 전파


class FakeMessage:
    """AbstractIncomingMessage 최소 대역 — body + process() 만 핸들러가 사용."""

    def __init__(self, body: bytes):
        self.body = body

    def process(self, requeue: bool = False):
        return _NullProcess()


def to_message(model: BaseModel) -> FakeMessage:
    """pydantic 입력 -> 핸들러가 받는 JSON bytes 메시지."""
    return FakeMessage(model.model_dump_json().encode())

# 고정 기준 시각 (deterministic).
T0 = datetime(2026, 6, 26, 12, 0, 0, tzinfo=UTC)
BOOT = datetime(2026, 6, 26, 0, 0, 0, tzinfo=UTC)
AGENT_START = datetime(2026, 6, 26, 0, 1, 0, tzinfo=UTC)


def _base(**over) -> dict:
    d = {
        "composite_id": "host-aaa",
        "machine_id": "machine-aaa",
        "agent_version": "1.2.3",
        "collected_at": T0,
        "hostname": "web-01",
        "message_id": uuid.uuid4(),
        "agent_started_at": AGENT_START,
        "boot_time": BOOT,
        "os_family": "linux",
    }
    d.update(over)
    return d


def make_inventory(**over) -> InventoryInput:
    payload = _base(**over)
    payload.setdefault("message_type", "inventory")
    payload.setdefault("os_id", "rocky")
    payload.setdefault("os_version", "9.3")
    payload.setdefault("cpu_cores", 4)
    payload.setdefault("cpu_model", "Xeon")
    payload.setdefault("mem_total_kb", 8_000_000)
    payload.setdefault("swap_total_kb", 2_000_000)
    payload.setdefault("ip_internal", ["10.0.0.5/24"])
    payload.setdefault("ip_external", ["203.0.113.7"])
    payload.setdefault("mac_addresses", ["aa:bb:cc:dd:ee:ff"])
    payload.setdefault("disks", [{"name": "sda", "size_bytes": 100, "type": "disk", "major": 8, "minor": 0}])
    payload.setdefault("mounts", [{"mount": "/", "fstype": "ext4", "total_bytes": 100, "major": 8, "minor": 1}])
    payload.setdefault("services", [{"unit": "sshd.service", "sub": "running"}])
    payload.setdefault(
        "listen_ports", [{"proto": "tcp", "addr": "0.0.0.0", "port": 22, "uid": 0, "pid": 1, "comm": "sshd"}]
    )
    return InventoryInput(**payload)


def make_metrics(**over) -> MetricsInput:
    payload = _base(**over)
    payload.setdefault("message_type", "metrics")
    payload.setdefault(
        "cpu_stat",
        {"user": 100, "nice": 0, "system": 50, "idle": 1000, "iowait": 5, "irq": 1, "softirq": 2, "steal": 0},
    )
    payload.setdefault("mem_total_kb", 8_000_000)
    payload.setdefault("mem_free_kb", 1_000_000)
    payload.setdefault("mem_available_kb", 4_000_000)
    payload.setdefault("swap_total_kb", 2_000_000)
    payload.setdefault("swap_free_kb", 2_000_000)
    payload.setdefault("load_1m", 0.5)
    payload.setdefault("disk_io", [{"device": "sda", "reads_completed": 10, "writes_completed": 20}])
    payload.setdefault("net_io", [{"interface": "eth0", "rx_bytes": 1000, "tx_bytes": 2000}])
    payload.setdefault("mounts", [{"mount": "/", "total_bytes": 100, "free_bytes": 40, "avail_bytes": 30}])
    return MetricsInput(**payload)


def make_error(**over) -> ErrorInput:
    payload = _base(**over)
    payload.setdefault("message_type", "error")
    payload.setdefault("error_code", "COLLECT_FAIL")
    payload.setdefault("error_message", "disk read timeout")
    payload.setdefault("failed_component", "collect")
    payload.setdefault("retry_count", 2)
    return ErrorInput(**payload)
