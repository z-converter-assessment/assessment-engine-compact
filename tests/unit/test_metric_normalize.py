"""metric_normalize.clamp_ceiling 단위 테스트 — cross-field 불변식 클램프."""

import pytest
from loguru import logger

from assessment_engine_compact.consumer.metric_normalize import clamp_ceiling


def _clamp(value, ceiling):
    return clamp_ceiling(value, ceiling, field="f", composite_id="c")


class TestClampCeiling:
    def test_value_below_ceiling_passes(self):
        assert _clamp(50, 100) == 50

    def test_value_equal_ceiling_passes(self):
        assert _clamp(100, 100) == 100

    def test_value_above_ceiling_clamped(self):
        assert _clamp(150, 100) == 100

    def test_none_value_passes(self):
        # 미수집 = NULL 보존, 0 으로 날조하지 않음.
        assert _clamp(None, 100) is None

    def test_none_ceiling_passes(self):
        assert _clamp(50, None) == 50

    def test_both_none(self):
        assert _clamp(None, None) is None

    def test_zero_value(self):
        assert _clamp(0, 100) == 0

    @pytest.mark.parametrize("value,ceiling,expected", [(1, 0, 0), (101, 100, 100), (99, 100, 99)])
    def test_boundary_matrix(self, value, ceiling, expected):
        assert _clamp(value, ceiling) == expected

    def test_clamp_logs_warning(self):
        # 클램프 발생 시 운영자 인지용 warning. loguru sink 를 직접 붙여 캡처 (pytest 캡처 메커니즘 비의존).
        records: list[str] = []
        sink_id = logger.add(records.append, level="WARNING", format="{message}")
        try:
            _clamp(150, 100)
        finally:
            logger.remove(sink_id)
        assert any("clamp" in r.lower() for r in records)

    def test_no_warning_when_within_bound(self):
        records: list[str] = []
        sink_id = logger.add(records.append, level="WARNING", format="{message}")
        try:
            _clamp(50, 100)
        finally:
            logger.remove(sink_id)
        assert records == []
