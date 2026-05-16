"""Logging setup for EasyDataset."""

from __future__ import annotations

import logging
import os
from pathlib import Path
from time import localtime, strftime


DEFAULT_LOG_FORMAT = "%(asctime)s %(levelname)s [%(name)s] %(message)s"
DEFAULT_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"
DEFAULT_LOG_DIR = Path("log")
DEFAULT_LOG_FILE = "easydataset.log"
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
    """Rotate one active log file by size with an inter-process file lock."""

    def __init__(self, log_dir: Path, max_bytes: int = DEFAULT_MAX_BYTES) -> None:
        self.log_dir = log_dir.resolve()
        self.max_bytes = max_bytes
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.lock_path = self.log_dir / f"{DEFAULT_LOG_FILE}.lock"
        self._lock_stream = self.lock_path.open("a+", encoding="utf-8")
        super().__init__(self.log_dir / DEFAULT_LOG_FILE, mode="a", encoding="utf-8")

    def emit(self, record: logging.LogRecord) -> None:
        with _FileLock(self._lock_stream):
            self._reopen_if_needed()
            if self._should_rotate(record):
                self._rotate()
            super().emit(record)

    def close(self) -> None:
        super().close()
        if not self._lock_stream.closed:
            self._lock_stream.close()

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
        active_path = Path(self.baseFilename)
        if active_path.exists() and active_path.stat().st_size > 0:
            active_path.rename(self._rotated_log_file())
        self.stream = self._open()

    def _reopen_if_needed(self) -> None:
        active_path = Path(self.baseFilename)
        if self.stream is None:
            self.stream = self._open()
            return
        if not active_path.exists():
            self.stream.close()
            self.stream = self._open()
            return

        active_stat = active_path.stat()
        stream_stat = os.fstat(self.stream.fileno())
        if active_stat.st_ino != stream_stat.st_ino or active_stat.st_dev != stream_stat.st_dev:
            self.stream.close()
            self.stream = self._open()

    def _rotated_log_file(self) -> Path:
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


class _FileLock:
    def __init__(self, stream) -> None:
        self.stream = stream

    def __enter__(self):
        import fcntl

        fcntl.flock(self.stream.fileno(), fcntl.LOCK_EX)
        return self

    def __exit__(self, exc_type, exc, tb):
        import fcntl

        fcntl.flock(self.stream.fileno(), fcntl.LOCK_UN)
        return False
