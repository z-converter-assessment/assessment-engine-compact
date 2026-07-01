"""initial schema — server_inventory + 4 시계열 hypertable

Revision ID: 0001
Revises:
Create Date: 2026-06-26

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # TimescaleDB extension — 시계열 4개 테이블의 hypertable 변환에 필수.
    op.execute("CREATE EXTENSION IF NOT EXISTS timescaledb CASCADE")

    op.create_table(
        "server_inventory",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("public_id", sa.UUID(as_uuid=False), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("composite_id", sa.String(length=64), nullable=False),
        sa.Column("machine_id", sa.String(length=64), nullable=True),
        sa.Column("hostname", sa.String(length=255), nullable=False),
        sa.Column("agent_version", sa.String(length=32), nullable=True),
        sa.Column("os_family", sa.String(length=16), nullable=True),
        sa.Column("os_id", sa.String(length=64), nullable=True),
        sa.Column("os_version", sa.String(length=64), nullable=True),
        sa.Column("os_codename", sa.String(length=64), nullable=True),
        sa.Column("kernel_version", sa.String(length=64), nullable=True),
        sa.Column("cpu_cores", sa.Integer(), nullable=True),
        sa.Column("cpu_model", sa.String(length=255), nullable=True),
        sa.Column("mem_total_kb", sa.BigInteger(), nullable=True),
        sa.Column("swap_total_kb", sa.BigInteger(), nullable=True),
        sa.Column("boot_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("agent_started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ip_internal", postgresql.ARRAY(sa.Text()), nullable=True),
        sa.Column("ip_external", postgresql.ARRAY(sa.Text()), nullable=True),
        sa.Column("mac_addresses", postgresql.ARRAY(sa.Text()), nullable=True),
        sa.Column("disks", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("mounts", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("services", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("listen_ports", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("public_id"),
        sa.UniqueConstraint("composite_id", name="uq_server_inventory_composite_id"),
    )

    op.create_table(
        "server_metrics",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("collected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("server_id", sa.Integer(), nullable=False),
        sa.Column("cpu_user", sa.BigInteger(), nullable=True),
        sa.Column("cpu_nice", sa.BigInteger(), nullable=True),
        sa.Column("cpu_system", sa.BigInteger(), nullable=True),
        sa.Column("cpu_idle", sa.BigInteger(), nullable=True),
        sa.Column("cpu_iowait", sa.BigInteger(), nullable=True),
        sa.Column("cpu_irq", sa.BigInteger(), nullable=True),
        sa.Column("cpu_softirq", sa.BigInteger(), nullable=True),
        sa.Column("cpu_steal", sa.BigInteger(), nullable=True),
        sa.Column("mem_total_kb", sa.BigInteger(), nullable=True),
        sa.Column("mem_free_kb", sa.BigInteger(), nullable=True),
        sa.Column("mem_available_kb", sa.BigInteger(), nullable=True),
        sa.Column("mem_buffers_kb", sa.BigInteger(), nullable=True),
        sa.Column("mem_cached_kb", sa.BigInteger(), nullable=True),
        sa.Column("swap_total_kb", sa.BigInteger(), nullable=True),
        sa.Column("swap_free_kb", sa.BigInteger(), nullable=True),
        sa.Column("load_1m", sa.Float(), nullable=True),
        sa.Column("load_5m", sa.Float(), nullable=True),
        sa.Column("load_15m", sa.Float(), nullable=True),
        sa.Column("boot_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("agent_started_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["server_id"], ["server_inventory.id"]),
        sa.PrimaryKeyConstraint("id", "collected_at"),
        sa.UniqueConstraint("server_id", "collected_at", name="uq_server_metrics_sid_ts"),
    )

    op.create_table(
        "server_disk_io",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("collected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("server_id", sa.Integer(), nullable=False),
        sa.Column("device", sa.String(length=128), nullable=False),
        sa.Column("reads_completed", sa.BigInteger(), nullable=True),
        sa.Column("writes_completed", sa.BigInteger(), nullable=True),
        sa.Column("sectors_read", sa.BigInteger(), nullable=True),
        sa.Column("sectors_written", sa.BigInteger(), nullable=True),
        sa.Column("boot_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("agent_started_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["server_id"], ["server_inventory.id"]),
        sa.PrimaryKeyConstraint("id", "collected_at"),
        sa.UniqueConstraint("server_id", "device", "collected_at", name="uq_server_disk_io_sid_dev_ts"),
    )

    op.create_table(
        "server_net_io",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("collected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("server_id", sa.Integer(), nullable=False),
        sa.Column("interface", sa.String(length=256), nullable=False),
        sa.Column("rx_bytes", sa.BigInteger(), nullable=True),
        sa.Column("tx_bytes", sa.BigInteger(), nullable=True),
        sa.Column("rx_packets", sa.BigInteger(), nullable=True),
        sa.Column("tx_packets", sa.BigInteger(), nullable=True),
        sa.Column("rx_errors", sa.Integer(), nullable=True),
        sa.Column("tx_errors", sa.Integer(), nullable=True),
        sa.Column("boot_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("agent_started_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["server_id"], ["server_inventory.id"]),
        sa.PrimaryKeyConstraint("id", "collected_at"),
        sa.UniqueConstraint("server_id", "interface", "collected_at", name="uq_server_net_io_sid_iface_ts"),
    )

    op.create_table(
        "server_mount_usage",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("collected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("server_id", sa.Integer(), nullable=False),
        sa.Column("mount", sa.String(length=255), nullable=False),
        sa.Column("total_bytes", sa.BigInteger(), nullable=True),
        sa.Column("free_bytes", sa.BigInteger(), nullable=True),
        sa.Column("avail_bytes", sa.BigInteger(), nullable=True),
        sa.Column("major", sa.Integer(), nullable=True),
        sa.Column("minor", sa.Integer(), nullable=True),
        sa.Column("boot_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("agent_started_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["server_id"], ["server_inventory.id"]),
        sa.PrimaryKeyConstraint("id", "collected_at"),
        sa.UniqueConstraint("server_id", "mount", "collected_at", name="uq_server_mount_usage_sid_mnt_ts"),
    )

    op.create_table(
        "server_error",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("message_id", sa.UUID(as_uuid=False), nullable=False),
        sa.Column("composite_id", sa.String(length=64), nullable=False),
        sa.Column("hostname", sa.String(length=255), nullable=False),
        sa.Column("agent_version", sa.String(length=32), nullable=True),
        sa.Column("os_family", sa.String(length=16), nullable=True),
        sa.Column("collected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("error_code", sa.String(length=64), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=False),
        sa.Column("failed_component", sa.String(length=16), nullable=False),
        sa.Column("retry_count", sa.Integer(), nullable=True),
        sa.Column("first_failed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("recovered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("boot_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("agent_started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("message_id", name="uq_server_error_message_id"),
    )
    op.create_index("ix_server_error_composite_collected", "server_error", ["composite_id", "collected_at"])

    # server_id 기준 시계열 조회용 인덱스 (다른 애플리케이션 read 경로 — 호스트별 최근값).
    for table in ("server_metrics", "server_disk_io", "server_net_io", "server_mount_usage"):
        op.create_index(f"ix_{table}_sid_ts", table, ["server_id", "collected_at"], unique=False)

    # 시계열 4개 테이블 -> TimescaleDB hypertable 변환. autogenerate 미지원이라 수동.
    # if_not_exists=true — 멱등성 (재시도 안전).
    for table in ("server_metrics", "server_disk_io", "server_net_io", "server_mount_usage"):
        op.execute(f"SELECT create_hypertable('{table}', 'collected_at', if_not_exists => true)")


def downgrade() -> None:
    op.drop_table("server_error")
    op.drop_table("server_mount_usage")
    op.drop_table("server_net_io")
    op.drop_table("server_disk_io")
    op.drop_table("server_metrics")
    op.drop_table("server_inventory")
