"""loguru 로깅 설정 — text(dev) / json(prod) 포맷 선택."""

import sys

from loguru import logger


def setup_logging(log_format: str) -> None:
    logger.remove()
    if log_format == "json":
        logger.add(sys.stderr, serialize=True, level="INFO")
    else:
        logger.add(sys.stderr, level="INFO", backtrace=False, diagnose=False)
