from abc import ABC, abstractmethod
from dataclasses import dataclass

from assessment_engine_compact.db.dtos.inbound import (
    ServerErrorCreate,
    ServerInventoryCreate,
    ServerMetricCreate,
)


@dataclass
class MetricInsertResult:
    """record_metrics 결과 — 4개 테이블 각각 INSERT 된 행 수. 멱등성 충돌 시 0."""

    metrics: int
    disk_io: int
    net_io: int
    mount_usage: int


class BaseCollectRepository(ABC):
    """Consumer 측 데이터 접근 인터페이스. 트랜잭션 경계는 호출자(`_db_retry`)가 관리."""

    @abstractmethod
    async def find_server_id(self, composite_id: str) -> int | None:
        """composite_id 단일 키로 server_inventory.id 조회. 없으면 None."""

    @abstractmethod
    async def upsert_server(self, data: ServerInventoryCreate) -> int:
        """composite_id UNIQUE 키 ON CONFLICT DO UPDATE upsert. server_inventory.id 반환."""

    @abstractmethod
    async def ensure_server_id(
        self,
        composite_id: str,
        fallback: ServerInventoryCreate,
    ) -> tuple[int, bool]:
        """metrics 핸들러 auto-register 캡슐화. find 후 없으면 fallback placeholder INSERT.

        반환 (server_id, auto_registered). True 면 placeholder 신규 등록.
        """

    @abstractmethod
    async def record_metrics(
        self,
        server_id: int,
        data: ServerMetricCreate,
    ) -> MetricInsertResult:
        """metrics 메시지 1건을 4개 시계열 테이블에 INSERT. 빈 list 차원은 skip.

        모두 ON CONFLICT DO NOTHING — 멱등성 자연키 흡수.
        """

    @abstractmethod
    async def record_error(self, data: ServerErrorCreate) -> bool:
        """에이전트 error 메시지 1건을 server_error 에 INSERT. message_id ON CONFLICT DO NOTHING.

        반환: True INSERT 됨 / False 중복(이미 적재됨).
        """
