"""Consumer 메시지 핸들러 sub-package — 3 routing key 별 팩토리 (inventory·metrics·error).

main.py 가 본 sub-package 에서 3 factory 를 import 해 aio-pika queue.consume 에 바인딩.
"""

from assessment_engine_compact.consumer.handlers._common import MessageHandler
from assessment_engine_compact.consumer.handlers.error import make_error_handler
from assessment_engine_compact.consumer.handlers.inventory import make_inventory_handler
from assessment_engine_compact.consumer.handlers.metrics import make_metrics_handler

__all__ = [
    "MessageHandler",
    "make_error_handler",
    "make_inventory_handler",
    "make_metrics_handler",
]
