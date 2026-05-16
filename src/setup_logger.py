"""Logging setup for EasyDataset."""

from __future__ import annotations

import logging
from pathlib import Path
from time import localtime, strftime


DEFAULT_LOG_FORMAT = "%(asctime)s %(levelname)s [%(name)s] %(message)s"
DEFAULT_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"
DEFAULT_LOG_DIR = Path("log")
DEFAULT_MAX_BYTES = 1024 * 1024


def setup_logger(
    name: str | None = None,
    log_dir: str | Path = DEFAULT_LOG_DIR,
    *,
    file_level: int = logging.DEBUG,
    console_level: int = logging.INFO,
    max_bytes: int = DEFAULT_MAX_BYTES,
) -> logging.Logger:
    """Initialize and return a logger.

    By default, DEBUG and above are written to timestamped files in log/, while
    INFO and above are written to the console.
    """

    logger = logging.getLogger(name)
    logger.setLevel(min(file_level, console_level))

    formatter = logging.Formatter(DEFAULT_LOG_FORMAT, datefmt=DEFAULT_DATE_FORMAT)
    log_path = Path(log_dir).expanduser()
    log_path.mkdir(parents=True, exist_ok=True)

    if not _has_file_handler(logger, log_path):
        file_handler = SizeRotatingFileHandler(log_path, max_bytes=max_bytes)
        file_handler.setLevel(file_level)
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)

    if not _has_console_handler(logger):
        console_handler = logging.StreamHandler()
        console_handler.setLevel(console_level)
        console_handler.setFormatter(formatter)
        logger.addHandler(console_handler)

    return logger


class SizeRotatingFileHandler(logging.FileHandler):
    """Rotate log files by size using timestamped filenames."""

    def __init__(self, log_dir: Path, max_bytes: int = DEFAULT_MAX_BYTES) -> None:
        self.log_dir = log_dir.resolve()
        self.max_bytes = max_bytes
        self.log_dir.mkdir(parents=True, exist_ok=True)
        super().__init__(self._new_log_file(), encoding="utf-8")

    def emit(self, record: logging.LogRecord) -> None:
        if self._should_rotate(record):
            self._rotate()
        super().emit(record)

    def _should_rotate(self, record: logging.LogRecord) -> bool:
        if self.max_bytes <= 0:
            return False

        message = f"{self.format(record)}{self.terminator}"
        current_size = Path(self.baseFilename).stat().st_size
        return current_size > 0 and (
            current_size + len(message.encode(self.encoding or "utf-8")) > self.max_bytes
        )

    def _rotate(self) -> None:
        if self.stream:
            self.stream.close()
            self.stream = None
        self.baseFilename = str(self._new_log_file())
        self.stream = self._open()

    def _new_log_file(self) -> Path:
        timestamp = strftime("%Y%m%d-%H%M%S", localtime())
        candidate = self.log_dir / f"{timestamp}.log"
        index = 1
        while candidate.exists():
            candidate = self.log_dir / f"{timestamp}-{index}.log"
            index += 1
        return candidate


def _has_file_handler(logger: logging.Logger, log_dir: Path) -> bool:
    resolved_log_dir = log_dir.resolve()
    for handler in logger.handlers:
        if isinstance(handler, SizeRotatingFileHandler) and handler.log_dir == resolved_log_dir:
            return True
    return False


def _has_console_handler(logger: logging.Logger) -> bool:
    for handler in logger.handlers:
        if isinstance(handler, logging.StreamHandler) and not isinstance(
            handler, logging.FileHandler
        ):
            return True
    return False
