"""_db_retry 단위 테스트 — 재시도/즉시-raise 분기 (DB 없이 fake 세션).

asyncio.sleep 패치로 지수 백오프 대기를 제거해 빠르게 검증.
"""

import pytest
from sqlalchemy.exc import IntegrityError, OperationalError

from assessment_engine_compact.consumer.handlers import _common
from assessment_engine_compact.consumer.handlers._common import _db_retry


class FakeSession:
    def __init__(self):
        self.committed = False

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def commit(self):
        self.committed = True


def _factories():
    sessions: list[FakeSession] = []

    def session_factory():
        s = FakeSession()
        sessions.append(s)
        return s

    def repo_factory(session):
        return session  # repo 는 안 쓰임 — fn 이 자체 동작

    return session_factory, repo_factory, sessions


def _operational() -> OperationalError:
    return OperationalError("stmt", {}, Exception("transient"))


def _integrity() -> IntegrityError:
    return IntegrityError("stmt", {}, Exception("unique violation"))


@pytest.fixture(autouse=True)
def _no_sleep(monkeypatch):
    async def _fake_sleep(_seconds):
        return None

    monkeypatch.setattr(_common.asyncio, "sleep", _fake_sleep)


async def test_success_first_attempt_commits():
    session_factory, repo_factory, sessions = _factories()

    async def fn(_repo):
        return "ok"

    result = await _db_retry(session_factory, repo_factory, fn)
    assert result == "ok"
    assert len(sessions) == 1
    assert sessions[0].committed is True


async def test_retries_transient_then_succeeds():
    session_factory, repo_factory, sessions = _factories()
    calls = {"n": 0}

    async def fn(_repo):
        calls["n"] += 1
        if calls["n"] < 3:
            raise _operational()
        return "recovered"

    result = await _db_retry(session_factory, repo_factory, fn)
    assert result == "recovered"
    assert calls["n"] == 3
    assert len(sessions) == 3  # 시도마다 새 세션


async def test_integrity_error_raises_immediately_no_retry():
    session_factory, repo_factory, sessions = _factories()
    calls = {"n": 0}

    async def fn(_repo):
        calls["n"] += 1
        raise _integrity()

    with pytest.raises(IntegrityError):
        await _db_retry(session_factory, repo_factory, fn)
    assert calls["n"] == 1  # 재시도 없음


async def test_exhausts_retries_then_raises():
    session_factory, repo_factory, sessions = _factories()
    calls = {"n": 0}

    async def fn(_repo):
        calls["n"] += 1
        raise _operational()

    with pytest.raises(OperationalError):
        await _db_retry(session_factory, repo_factory, fn)
    assert calls["n"] == 3  # 최대 3회
