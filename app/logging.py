"""Настройка логирования без утечки секретов."""

from __future__ import annotations

import logging

NOISY_LOGGERS = ("httpx", "httpcore", "openai")


def configure_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        force=True,
    )
    for name in NOISY_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)
