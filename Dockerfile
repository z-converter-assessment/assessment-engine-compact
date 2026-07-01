# syntax=docker/dockerfile:1.7
#
# Prod 이미지 — wheel install 기반. 단일 컴포넌트(consumer) 전용.
#
# Multi-stage: (1) builder = uv wheel build (migrations·alembic.ini force-include 동봉)
#              (2) runtime = wheel pip install + non-root. 빌드 도구 runtime 미잔존 (크기·CVE 최소).

# ─── (1) builder — wheel 빌드 ─────────────────────────────────────────────
FROM python:3.12-slim AS builder

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    UV_LINK_MODE=copy

WORKDIR /build

# hadolint ignore=DL3013
RUN pip install --no-cache-dir uv

# Layer cache — 변경 빈도 낮은 pyproject 먼저.
COPY pyproject.toml ./

# Source + migrations + alembic.ini (hatch force-include 가 wheel 안 동봉).
COPY src ./src
COPY migrations ./migrations
COPY alembic.ini ./

# 단일 wheel 산출 -> /dist.
RUN uv build --wheel --out-dir /dist


# ─── (2) runtime — wheel install + non-root ───────────────────────────────
FROM python:3.12-slim AS runtime

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# wheel 안에 src + migrations + _alembic.ini 동봉. pip 이 transitive deps 도 install.
COPY --from=builder /dist/*.whl /tmp/
RUN pip install --no-cache-dir /tmp/*.whl && \
    rm /tmp/*.whl

# Non-root (prod 정석) — uid/gid 1000 고정.
RUN groupadd --system --gid 1000 app && \
    useradd  --system --uid 1000 --gid app --no-create-home --shell /usr/sbin/nologin app && \
    chown -R app:app /app
USER app

LABEL org.opencontainers.image.title="ZConverter Assessment Engine Compact" \
      org.opencontainers.image.description="Agent MQ consumer -> TimescaleDB ingest (inventory/metrics/error)" \
      org.opencontainers.image.licenses="Proprietary" \
      org.opencontainers.image.vendor="ZConverter"

# ENTRYPOINT 가 `python -m`, CMD 가 consumer 모듈.
#   consumer: docker run image            -> python -m assessment_engine_compact.consumer
#   migrate : entrypoint override (compose) 로 alembic 실행.
ENTRYPOINT ["python", "-m"]
CMD ["assessment_engine_compact.consumer"]
