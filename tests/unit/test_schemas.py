"""schemas 단위 테스트 — pydantic 검증 경계.

검증 책임: 계약 진화(extra=ignore), 필수 필드, Literal enum, IP 리스트 validator, ge/gt 제약,
error_message 빈 문자열 허용.
"""

import uuid

import pytest
from pydantic import ValidationError

from assessment_engine_compact.consumer.schemas import InventoryInput, MetricsInput
from factories import T0, make_error, make_inventory, make_metrics


class TestMessageBaseContract:
    def test_extra_fields_ignored(self):
        # 계약 진화 — agent 가 새 필드를 추가해도 통과·무시 (extra=ignore).
        inv = make_inventory(brand_new_field_from_future_agent="surprise")
        assert not hasattr(inv, "brand_new_field_from_future_agent")

    def test_missing_required_field_raises(self):
        with pytest.raises(ValidationError):
            InventoryInput(message_type="inventory")  # composite_id 등 필수 누락

    def test_message_id_parsed_as_uuid(self):
        mid = uuid.uuid4()
        inv = make_inventory(message_id=str(mid))
        assert inv.message_id == mid

    def test_composite_id_max_length_enforced(self):
        with pytest.raises(ValidationError):
            make_inventory(composite_id="x" * 65)


class TestInventoryIpValidator:
    @pytest.mark.parametrize("ip", ["10.0.0.5", "10.0.0.5/24", "192.168.1.0/24", "2001:db8::1", "2001:db8::/32"])
    def test_accepts_bare_and_cidr(self, ip):
        inv = make_inventory(ip_internal=[ip])
        assert inv.ip_internal == [ip]

    def test_rejects_non_ip_string(self):
        with pytest.raises(ValidationError):
            make_inventory(ip_internal=["not-an-ip"])

    def test_rejects_non_list(self):
        with pytest.raises(ValidationError):
            make_inventory(ip_internal="10.0.0.5")

    def test_ip_external_none_allowed(self):
        inv = make_inventory(ip_external=None)
        assert inv.ip_external is None


class TestInventoryEnums:
    def test_os_family_literal(self):
        with pytest.raises(ValidationError):
            make_inventory(os_family="macos")

    def test_listen_port_proto_literal(self):
        with pytest.raises(ValidationError):
            make_inventory(
                listen_ports=[{"proto": "sctp", "addr": "0.0.0.0", "port": 22}]
            )

    def test_listen_port_range(self):
        with pytest.raises(ValidationError):
            make_inventory(listen_ports=[{"proto": "tcp", "addr": "0.0.0.0", "port": 70000}])

    def test_os_family_optional_none(self):
        inv = make_inventory(os_family=None)
        assert inv.os_family is None


class TestMetrics:
    def test_cpu_stat_optional(self):
        m = make_metrics(cpu_stat=None)
        assert m.cpu_stat is None

    def test_negative_value_rejected(self):
        with pytest.raises(ValidationError):
            make_metrics(mem_free_kb=-1)

    def test_load_negative_rejected(self):
        with pytest.raises(ValidationError):
            make_metrics(load_1m=-0.1)

    def test_nested_lists_default_empty(self):
        m = make_metrics(disk_io=[], net_io=[], mounts=[])
        assert m.disk_io == [] and m.net_io == [] and m.mounts == []

    def test_cpu_stat_requires_all_fields(self):
        with pytest.raises(ValidationError):
            make_metrics(cpu_stat={"user": 1})  # 나머지 누락


class TestError:
    def test_empty_error_message_allowed(self):
        # 발행 측 NULL fallback 흡수 — 빈 문자열 허용.
        e = make_error(error_message="")
        assert e.error_message == ""

    def test_failed_component_literal(self):
        with pytest.raises(ValidationError):
            make_error(failed_component="reboot")

    def test_retry_count_optional(self):
        e = make_error(retry_count=None)
        assert e.retry_count is None

    def test_recovery_fields_optional(self):
        e = make_error()
        assert e.first_failed_at is None
        assert e.recovered_at is None


def test_json_roundtrip_validation():
    # model_validate_json 경로 (핸들러가 message.body 로 받는 형태) 검증.
    m = make_metrics()
    raw = m.model_dump_json().encode()
    parsed = MetricsInput.model_validate_json(raw)
    assert parsed.composite_id == m.composite_id
    assert parsed.collected_at == T0
