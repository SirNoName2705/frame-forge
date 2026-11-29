"""Central timestamped logger for frame-forge writing to ./logs/."""

from __future__ import annotations

import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

_CONFIGURED = False
_LOG_FILE_PATH: Path | None = None


def _default_logs_dir() -> Path:
    env_logs = os.environ.get("FRAME_FORGE_LOGS_DIR")
    if env_logs:
        return Path(env_logs).expanduser().resolve()

    pkg_root = Path(__file__).resolve().parents[2]
    if (pkg_root / "pyproject.toml").is_file() or (pkg_root / "local").is_dir():
        return pkg_root / "logs"

    xdg_state = os.environ.get("XDG_STATE_HOME")
    base = Path(xdg_state).expanduser() if xdg_state else (Path.home() / ".local" / "state")
    return base / "frame-forge" / "logs"


def configure_logging(logs_dir: Path | None = None, level: int | str | None = None) -> Path:
    """Initialize central file + stderr logging once and return the active log file path."""
    global _CONFIGURED, _LOG_FILE_PATH

    target_dir = (logs_dir or _default_logs_dir()).expanduser().resolve()
    target_dir.mkdir(parents=True, exist_ok=True)
    log_file = target_dir / "frame-forge.log"

    resolved_level: int
    if level is None:
        env_level = os.environ.get("FRAME_FORGE_LOG_LEVEL", "INFO").upper()
        resolved_level = getattr(logging, env_level, logging.INFO)
    elif isinstance(level, str):
        resolved_level = getattr(logging, level.upper(), logging.INFO)
    else:
        resolved_level = level

    root_logger = logging.getLogger("frame_forge")
    root_logger.setLevel(resolved_level)
    root_logger.propagate = False

    if _CONFIGURED and _LOG_FILE_PATH == log_file:
        return log_file

    for handler in list(root_logger.handlers):
        root_logger.removeHandler(handler)
        handler.close()

    formatter = logging.Formatter(
        fmt="%(asctime)s.%(msecs)03d [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    file_handler = RotatingFileHandler(
        log_file,
        maxBytes=5 * 1024 * 1024,
        backupCount=3,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    root_logger.addHandler(file_handler)

    stderr_handler = logging.StreamHandler(sys.stderr)
    stderr_handler.setFormatter(formatter)
    root_logger.addHandler(stderr_handler)

    _CONFIGURED = True
    _LOG_FILE_PATH = log_file
    return log_file


def get_logger(name: str = "frame_forge") -> logging.Logger:
    """Return a child logger under 'frame_forge', ensuring logging is configured."""
    if not _CONFIGURED:
        configure_logging()
    full_name = name if name == "frame_forge" or name.startswith("frame_forge.") else f"frame_forge.{name}"
    return logging.getLogger(full_name)
