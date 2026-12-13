"""Centralized logging configuration for SENTINEL AI."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from config import LOGS_DIR

_LOGGER_NAME = "sentinel_ai"


def setup_logger(level: str = "INFO", logs_dir: Path | str = LOGS_DIR) -> logging.Logger:
    """Configure and return the application logger with rotating file and console output."""
    log_path = Path(logs_dir)
    log_path.mkdir(parents=True, exist_ok=True)
    log_file = log_path / "sentinel.log"

    logger = logging.getLogger(_LOGGER_NAME)
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    logger.setLevel(numeric_level)

    if not logger.handlers:
        formatter = logging.Formatter(
            fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(threadName)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )

        file_handler = RotatingFileHandler(
            log_file,
            maxBytes=5 * 1024 * 1024,
            backupCount=5,
            encoding="utf-8",
        )
        file_handler.setFormatter(formatter)
        file_handler.setLevel(numeric_level)

        console_handler = logging.StreamHandler()
        console_handler.setFormatter(formatter)
        console_handler.setLevel(numeric_level)

        logger.addHandler(file_handler)
        logger.addHandler(console_handler)
        logger.propagate = False
    else:
        set_log_level(level)

    return logger


def set_log_level(level: str) -> None:
    """Dynamically update the log level across all handlers."""
    logger = logging.getLogger(_LOGGER_NAME)
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    logger.setLevel(numeric_level)
    for handler in logger.handlers:
        handler.setLevel(numeric_level)


def get_logger(name: str | None = None) -> logging.Logger:
    """Get a child logger under sentinel_ai."""
    base = logging.getLogger(_LOGGER_NAME)
    if not base.handlers:
        setup_logger()
    return base.getChild(name) if name else base
