"""컨테이너 + 마이그레이션 부팅 검증 — hypertable 변환까지 적용됐는지 확인."""

from sqlalchemy import text


async def test_schema_and_hypertables_present(db_session):
    # 6개 테이블 존재
    rows = (
        await db_session.execute(
            text(
                "SELECT tablename FROM pg_tables "
                "WHERE schemaname='public' AND tablename LIKE 'server_%' ORDER BY tablename"
            )
        )
    ).scalars().all()
    assert set(rows) == {
        "server_disk_io",
        "server_error",
        "server_inventory",
        "server_metrics",
        "server_mount_usage",
        "server_net_io",
    }

    # 시계열 4개 테이블이 hypertable 로 변환됐는지 (TimescaleDB 카탈로그 조회)
    hypertables = (
        await db_session.execute(
            text("SELECT hypertable_name FROM timescaledb_information.hypertables ORDER BY hypertable_name")
        )
    ).scalars().all()
    assert set(hypertables) == {"server_disk_io", "server_metrics", "server_mount_usage", "server_net_io"}
