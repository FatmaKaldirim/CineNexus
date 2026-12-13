"""Opt-in UTC logging for ETL with redaction and bounded file rotation."""

import logging
import time
from copy import copy
from logging.handlers import RotatingFileHandler
from pathlib import Path
from threading import RLock

from etl.config import Config
from etl.utils.security import redact_text, redact_value, safe_label

_lock = RLock()
_null_handler = logging.NullHandler()
_handlers: list[logging.Handler] = []
_settings: tuple[object, ...] | None = None
_FORMAT = (
    "%(asctime)s | %(levelname)s | %(name)s | source=%(source)s | "
    "operation=%(operation)s | %(message)s"
)


class _UTCFormatter(logging.Formatter):
    converter = time.gmtime


class _SafeRecord(logging.Filter):
    def filter(self, record: logging.LogRecord) -> logging.LogRecord:
        # Python 3.12 lets each handler receive this safe copy of the record.
        safe = copy(record)
        try:
            safe.args = redact_value(record.args)
            safe.msg = redact_text(safe.getMessage())
            safe.source = safe_label(str(getattr(record, "source", "-")))
            safe.operation = safe_label(str(getattr(record, "operation", "-")))
        except Exception:
            safe.msg = "A log record could not be rendered safely."
            safe.source = safe.operation = "-"
        if record.exc_info and record.exc_info[0]:
            safe.msg += f" | exception={record.exc_info[0].__name__}"
        safe.name = safe_label(record.name)
        safe.args = ()
        safe.exc_info = None
        safe.exc_text = None
        safe.stack_info = None
        return safe


class _RotatingFileHandler(RotatingFileHandler):
    def doRollover(self) -> None:
        if self.backupCount:
            super().doRollover()
        else:
            # The standard handler keeps appending when backupCount is zero.
            if self.stream is not None:
                self.stream.close()
                self.stream = None
            Path(self.baseFilename).write_bytes(b"")


def _etl_logger() -> logging.Logger:
    logger = logging.getLogger("etl")
    logger.propagate = False
    logger.addHandler(_null_handler)
    return logger


def get_logger(name: str) -> logging.Logger:
    """Return an ETL logger without opening log files or touching the root."""
    with _lock:
        _etl_logger()
        if name != "etl" and not name.startswith("etl."):
            name = f"etl.{name}"
        return logging.getLogger(name)


def setup_logging() -> logging.Logger:
    """Enable or reconfigure the ETL console and file outputs from Config."""
    global _settings

    with _lock:
        Config.validate_logging()
        settings = (
            Config.LOG_LEVEL, Config.LOG_TO_CONSOLE, Config.LOG_TO_FILE,
            Config.LOG_FILE, Config.LOG_MAX_BYTES, Config.LOG_BACKUP_COUNT,
        )
        logger = _etl_logger()
        if _settings == settings:
            return logger

        handlers: list[logging.Handler] = []
        if Config.LOG_TO_FILE:
            path = Path(Config.LOG_FILE)
            path.parent.mkdir(parents=True, exist_ok=True)
            handlers.append(_RotatingFileHandler(
                path,
                maxBytes=Config.LOG_MAX_BYTES,
                backupCount=Config.LOG_BACKUP_COUNT,
                encoding="utf-8",
                delay=True,
            ))
        if Config.LOG_TO_CONSOLE:
            handlers.append(logging.StreamHandler())

        formatter = _UTCFormatter(_FORMAT, datefmt="%Y-%m-%dT%H:%M:%SZ")
        for handler in handlers:
            handler.addFilter(_SafeRecord())
            handler.setFormatter(formatter)

        shutdown_logging()
        level = logging.getLevelNamesMapping()[Config.LOG_LEVEL]
        logger.setLevel(level)
        for handler in handlers:
            handler.setLevel(level)
            logger.addHandler(handler)
        _handlers.extend(handlers)
        _settings = settings
        return logger


def shutdown_logging() -> None:
    """Release ETL-owned handlers, including Windows file handles."""
    global _settings

    with _lock:
        logger = _etl_logger()
        for handler in _handlers:
            logger.removeHandler(handler)
            handler.close()
        _handlers.clear()
        _settings = None
