from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Index, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from assessment_engine_compact.db.models.base import Base


class ServerError(Base):
    """에이전트가 발행한 error 메시지(collect/publish 실패 보고) 이력.

    inventory/metrics 와 동일 위상의 도메인 이벤트 적재. server_inventory 와는 composite_id 로 조인
    (server_id FK 안 둠 — error 가 서버 등록보다 먼저 도착해도 placeholder 생성 없이 그대로 보존).
    멱등성은 message_id UNIQUE — at-least-once 재전송이 ON CONFLICT DO NOTHING 으로 흡수.
    """

    __tablename__ = "server_error"
    __table_args__ = (
        UniqueConstraint("message_id", name="uq_server_error_message_id"),
        # 다른 애플리케이션 read 경로 — 호스트별 최근 에러 조회.
        Index("ix_server_error_composite_collected", "composite_id", "collected_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 발행 측 메시지 식별자 — 멱등 키.
    message_id: Mapped[str] = mapped_column(UUID(as_uuid=False), nullable=False)

    composite_id: Mapped[str] = mapped_column(String(64), nullable=False)
    hostname: Mapped[str] = mapped_column(String(255), nullable=False)
    agent_version: Mapped[str | None] = mapped_column(String(32))
    os_family: Mapped[str | None] = mapped_column(String(16))

    collected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    error_code: Mapped[str] = mapped_column(String(64), nullable=False)
    error_message: Mapped[str] = mapped_column(Text, nullable=False)
    failed_component: Mapped[str] = mapped_column(String(16), nullable=False)  # "collect" | "publish"
    retry_count: Mapped[int | None] = mapped_column(Integer)
    first_failed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    recovered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    boot_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    agent_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # 적재 시각 — 수신 경계 기록 (collected_at = 에이전트 시각과 구분).
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False
    )
