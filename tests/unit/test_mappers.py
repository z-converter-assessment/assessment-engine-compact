"""mappers 단위 테스트 — schema -> DTO 변환 정확성."""

from assessment_engine_compact.consumer.mappers import (
    build_placeholder_inventory,
    to_error_create,
    to_inventory_create,
    to_metric_create,
)
from factories import AGENT_START, BOOT, T0, make_error, make_inventory, make_metrics


class TestToInventoryCreate:
    def test_scalar_fields_passthrough(self):
        dto = to_inventory_create(make_inventory())
        assert dto.composite_id == "host-aaa"
        assert dto.os_family == "linux"
        assert dto.cpu_cores == 4
        assert dto.collected_at == T0
        assert dto.boot_time == BOOT
        assert dto.agent_started_at == AGENT_START

    def test_nested_collections_mapped_to_dicts(self):
        dto = to_inventory_create(make_inventory())
        assert dto.disks == [{"name": "sda", "size_bytes": 100, "type": "disk", "major": 8, "minor": 0}]
        assert dto.mounts == [{"mount": "/", "fstype": "ext4", "total_bytes": 100, "major": 8, "minor": 1}]
        assert dto.services == [{"unit": "sshd.service", "sub": "running"}]
        assert dto.listen_ports == [
            {"proto": "tcp", "addr": "0.0.0.0", "port": 22, "uid": 0, "pid": 1, "comm": "sshd"}
        ]

    def test_services_none_preserved(self):
        # non-systemd host — services None 은 None 으로 보존 (빈 리스트로 변환하지 않음).
        dto = to_inventory_create(make_inventory(services=None))
        assert dto.services is None

    def test_empty_listen_ports(self):
        dto = to_inventory_create(make_inventory(listen_ports=[]))
        assert dto.listen_ports == []


class TestToMetricCreate:
    def test_cpu_stat_expanded(self):
        dto = to_metric_create(make_metrics())
        assert dto.cpu_user == 100
        assert dto.cpu_system == 50
        assert dto.cpu_steal == 0

    def test_cpu_none_yields_all_none(self):
        dto = to_metric_create(make_metrics(cpu_stat=None))
        assert dto.cpu_user is None
        assert dto.cpu_idle is None
        assert dto.cpu_steal is None

    def test_mem_available_clamped_to_total(self):
        # mem_available > mem_total 이면 클램프 (used 음수 방지).
        dto = to_metric_create(make_metrics(mem_total_kb=1000, mem_available_kb=5000))
        assert dto.mem_available_kb == 1000

    def test_swap_free_clamped_to_total(self):
        dto = to_metric_create(make_metrics(swap_total_kb=100, swap_free_kb=999))
        assert dto.swap_free_kb == 100

    def test_clamp_not_applied_when_within_bound(self):
        dto = to_metric_create(make_metrics(mem_total_kb=8000, mem_available_kb=4000))
        assert dto.mem_available_kb == 4000

    def test_nested_entries_mapped(self):
        dto = to_metric_create(make_metrics())
        assert len(dto.disk_io) == 1 and dto.disk_io[0].device == "sda"
        assert len(dto.net_io) == 1 and dto.net_io[0].interface == "eth0"
        assert len(dto.mounts) == 1 and dto.mounts[0].mount == "/"

    def test_mount_major_minor_carried(self):
        dto = to_metric_create(make_metrics(mounts=[{"mount": "/data", "major": 0, "minor": 5}]))
        assert dto.mounts[0].major == 0
        assert dto.mounts[0].minor == 5


class TestBuildPlaceholderInventory:
    def test_dynamic_fields_carried(self):
        ph = build_placeholder_inventory(make_metrics())
        assert ph.composite_id == "host-aaa"
        assert ph.hostname == "web-01"
        assert ph.agent_version == "1.2.3"
        assert ph.collected_at == T0

    def test_static_fields_blank(self):
        # 정적 정보는 None/빈 배열 — 다음 진짜 inventory 가 채움.
        ph = build_placeholder_inventory(make_metrics())
        assert ph.os_family is None
        assert ph.os_id is None
        assert ph.cpu_cores is None
        assert ph.disks == []
        assert ph.listen_ports == []
        assert ph.services is None


class TestToErrorCreate:
    def test_message_id_stringified(self):
        e = make_error()
        dto = to_error_create(e)
        assert dto.message_id == str(e.message_id)

    def test_fields_passthrough(self):
        dto = to_error_create(make_error())
        assert dto.error_code == "COLLECT_FAIL"
        assert dto.failed_component == "collect"
        assert dto.retry_count == 2
        assert dto.composite_id == "host-aaa"

    def test_empty_message_preserved(self):
        dto = to_error_create(make_error(error_message=""))
        assert dto.error_message == ""
