"""메트릭 canonical 정규화 경계 — 저장 전 cross-field 불변식 강제 (defense in depth).

에이전트가 OS API raw 를 canonical(Linux /proc 단위)로 변환하지만, 컨슈머는 신뢰하지 않고 저장 전
한 번 더 게이트한다. used = total - free/available 가 음수가 되는 것을 원천 차단:
- swap_free_kb     <= swap_total_kb
- mem_available_kb <= mem_total_kb

per-field 음수(<0)는 schema `Field(ge=0)` 가 1차 차단 — 본 모듈은 cross-field 불변식만 담당.
"""

from loguru import logger


def clamp_ceiling(
    value: int | None,
    ceiling: int | None,
    *,
    field: str,
    composite_id: str | None,
) -> int | None:
    """`value` 가 `ceiling`(total) 을 초과하면 ceiling 으로 클램프 — used 음수 방지.

    둘 중 하나라도 None 이면 그대로 통과 (미수집 = NULL 보존, 0 으로 날조하지 않음).
    """
    if value is None or ceiling is None or value <= ceiling:
        return value
    logger.warning(
        "metric canonical clamp field={} value={} exceeds ceiling={} -> clamped composite_id={}",
        field,
        value,
        ceiling,
        composite_id,
    )
    return ceiling
