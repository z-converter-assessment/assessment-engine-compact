"""컴팩트 컨슈머 Settings 단일 진실.

원본 엔진 config 에서 web·redis·zdm·task·report 관련 필드를 전부 제거하고, 적재 경로에
필요한 PostgreSQL/TimescaleDB + RabbitMQ 만 남긴 최소 설정. 우선순위: OS env > .env(cwd) > 코드 default.
"""

import os
from typing import Literal

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# secret 주입 채널은 인프라 책임 — env 우선, secrets_dir(디렉토리 존재 시) fallback 만 지원.
_SECRETS_DIR = os.environ.get("SECRETS_DIR", "/run/secrets")
_SECRETS_DIR = _SECRETS_DIR if os.path.isdir(_SECRETS_DIR) else None

# prod 기동 거부할 약한 값. "assessment"(dev default)는 허용 — 빈값·뻔한 값만 차단.
_WEAK_VALUES = frozenset({"", "password", "admin", "root", "changeme"})


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        secrets_dir=_SECRETS_DIR,
        extra="ignore",
    )

    app_env: Literal["dev", "staging", "prod"] = "dev"
    log_format: Literal["text", "json"] = "text"

    # ─── PostgreSQL / TimescaleDB ────────────────────────────────────────────
    postgres_host: str = "postgres"
    postgres_db: str = "assessment"
    postgres_user: str = "assessment"
    postgres_password: SecretStr = SecretStr("changeme")
    postgres_port: int = 5432

    # SQLAlchemy 엔진 SQL echo — dev 디버깅 전용. 운영 false 유지.
    sqlalchemy_echo: bool = False

    # ─── RabbitMQ ────────────────────────────────────────────────────────────
    rabbitmq_host: str = "rabbitmq"
    rabbitmq_port: int = 5672
    rabbitmq_vhost: str = "/assessment"  # 에이전트 전용 vhost
    rabbitmq_user: str = "assessment"
    rabbitmq_password: SecretStr = SecretStr("changeme")
    rabbitmq_exchange: str = "assessment"
    rabbitmq_routing_key_inventory: str = "server.inventory"
    rabbitmq_routing_key_metrics: str = "server.metrics"
    rabbitmq_routing_key_error: str = "server.error"

    # prefetch — 미확인 메시지 동시 처리 상한 (역압).
    rabbitmq_prefetch_count: int = 10

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password.get_secret_value()}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def broker_url(self) -> str:
        # vhost '/' 는 AMQP URL 에서 %2F 인코딩 ('/assessment' -> '%2Fassessment').
        encoded_vhost = self.rabbitmq_vhost.replace("/", "%2F")
        return (
            f"amqp://{self.rabbitmq_user}:{self.rabbitmq_password.get_secret_value()}"
            f"@{self.rabbitmq_host}:{self.rabbitmq_port}/{encoded_vhost}"
        )

    @model_validator(mode="after")
    def _validate_prod_secrets(self) -> "Settings":
        if self.app_env != "prod":
            return self
        if self.postgres_password.get_secret_value() in _WEAK_VALUES:
            raise ValueError("POSTGRES_PASSWORD is unset or uses a dev default in prod.")
        if self.rabbitmq_password.get_secret_value() in _WEAK_VALUES:
            raise ValueError("RABBITMQ_PASSWORD is unset or uses a dev default in prod.")
        return self


settings = Settings()
