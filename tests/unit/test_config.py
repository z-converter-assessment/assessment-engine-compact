"""config 단위 테스트 — URL 합성 + prod weak-secret 거부."""

import pytest
from pydantic import SecretStr, ValidationError

from assessment_engine_compact.config import Settings


def _settings(**over):
    # .env 무시 + 명시 자격으로 격리 (CI 환경변수 간섭 차단).
    base = {
        "_env_file": None,
        "postgres_host": "db",
        "postgres_port": 5432,
        "postgres_db": "assessment",
        "postgres_user": "assessment",
        "postgres_password": SecretStr("s3cret"),
        "rabbitmq_host": "mq",
        "rabbitmq_port": 5672,
        "rabbitmq_vhost": "/assessment",
        "rabbitmq_user": "assessment",
        "rabbitmq_password": SecretStr("s3cret"),
    }
    base.update(over)
    return Settings(**base)


class TestUrls:
    def test_database_url_asyncpg(self):
        s = _settings()
        assert s.database_url == "postgresql+asyncpg://assessment:s3cret@db:5432/assessment"

    def test_broker_url_encodes_vhost_slash(self):
        # vhost '/' 는 AMQP URL 에서 %2F 로 인코딩.
        s = _settings(rabbitmq_vhost="/assessment")
        assert s.broker_url == "amqp://assessment:s3cret@mq:5672/%2Fassessment"

    def test_broker_url_root_vhost(self):
        s = _settings(rabbitmq_vhost="/")
        assert s.broker_url.endswith("/%2F")


class TestProdSecretValidation:
    def test_dev_allows_weak_default(self):
        # dev 는 weak default 허용 (검증 우회).
        s = _settings(app_env="dev", postgres_password=SecretStr("changeme"))
        assert s.app_env == "dev"

    def test_prod_rejects_weak_postgres_password(self):
        with pytest.raises(ValidationError):
            _settings(app_env="prod", postgres_password=SecretStr("changeme"))

    def test_prod_rejects_weak_rabbitmq_password(self):
        with pytest.raises(ValidationError):
            _settings(app_env="prod", rabbitmq_password=SecretStr(""))

    def test_prod_passes_with_strong_secrets(self):
        s = _settings(app_env="prod")
        assert s.app_env == "prod"


def test_defaults_match_env_example():
    # 코드 default 가 .env.example 과 어긋나지 않는지 (기본값 회귀 방지) 핵심만.
    s = _settings(_env_file=None)
    assert s.rabbitmq_routing_key_inventory == "server.inventory"
    assert s.rabbitmq_routing_key_metrics == "server.metrics"
    assert s.rabbitmq_routing_key_error == "server.error"
    assert s.rabbitmq_prefetch_count == 10
