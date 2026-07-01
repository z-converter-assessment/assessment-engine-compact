"""_QueueBinding.queue_arguments 단위 테스트 — 큐 선언 arguments 합성.

DLX 라우팅은 항상, TTL/max-length 는 설정된 경우만 포함되는지 검증.
"""

from assessment_engine_compact.consumer.main import _QueueBinding


async def _noop_handler(_message):  # MessageHandler 시그니처 대역
    return None


def _binding(**over) -> _QueueBinding:
    base = {
        "queue_name": "server.metrics",
        "routing_key": "server.metrics",
        "handler": _noop_handler,
        "ttl_ms": None,
        "max_len": None,
    }
    base.update(over)
    return _QueueBinding(**base)


def test_dlx_keys_always_present():
    args = _binding().queue_arguments("assessment.dlx")
    assert args == {
        "x-dead-letter-exchange": "assessment.dlx",
        "x-dead-letter-routing-key": "server.metrics",
    }


def test_ttl_and_maxlen_included_when_set():
    args = _binding(ttl_ms=1000, max_len=500).queue_arguments("dlx")
    assert args["x-message-ttl"] == 1000
    assert args["x-max-length"] == 500


def test_ttl_only():
    args = _binding(ttl_ms=1000).queue_arguments("dlx")
    assert args["x-message-ttl"] == 1000
    assert "x-max-length" not in args


def test_maxlen_only():
    args = _binding(max_len=500).queue_arguments("dlx")
    assert args["x-max-length"] == 500
    assert "x-message-ttl" not in args
