"""Central timestamped per-run session logger for frame-forge writing to ./logs/."""

from __future__ import annotations

import contextlib
import logging
import os
import re
import sys
from datetime import datetime
from pathlib import Path

MAX_SESSION_LOGS = 5
SESSION_LOG_ENV = "_FRAME_FORGE_SESSION_LOG"
_SESSION_LOG_RE = re.compile(r"^session-\d{8}-\d{6}-\d{6}-p\d+(?:-\d+)?\.log$")

_CONFIGURED = False
_LOG_FILE_PATH: Path | None = None
_LOGS_DIR: Path | None = None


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


def is_managed_session_log(path: Path) -> bool:
    """Return True only for auto-managed session log filenames (never manual crash logs)."""
    return bool(_SESSION_LOG_RE.fullmatch(path.name))


def list_session_logs(logs_dir: Path | None = None) -> list[Path]:
    """Return managed per-run session logs in chronological filename order."""
    target_dir = (logs_dir or _default_logs_dir()).expanduser().resolve()
    if not target_dir.is_dir():
        return []
    return sorted(
        (
            path
            for path in target_dir.iterdir()
            if path.is_file() and not path.is_symlink() and is_managed_session_log(path)
        ),
        key=lambda p: p.name,
    )


def get_log_file_path() -> Path | None:
    """Return the active session log file path if logging is configured."""
    return _LOG_FILE_PATH


def _allocate_session_log_path(target_dir: Path) -> Path:
    now = datetime.now().astimezone()
    stamp = now.strftime("%Y%m%d-%H%M%S-%f")
    pid = os.getpid()
    candidate = target_dir / f"session-{stamp}-p{pid}.log"
    suffix = 2
    while candidate.exists():
        candidate = target_dir / f"session-{stamp}-p{pid}-{suffix}.log"
        suffix += 1
    return candidate


def _update_latest_symlink(target_dir: Path, log_file: Path) -> None:
    latest = target_dir / "latest.log"
    tmp_link = target_dir / f".latest.log.tmp.{os.getpid()}"
    with contextlib.suppress(OSError):
        if tmp_link.exists() or tmp_link.is_symlink():
            tmp_link.unlink()
        tmp_link.symlink_to(log_file.name)
        os.replace(tmp_link, latest)


def _prune_session_logs(target_dir: Path, active_log: Path, max_sessions: int) -> None:
    if max_sessions <= 0:
        return
    managed = list_session_logs(target_dir)
    if is_managed_session_log(active_log):
        others = [p for p in managed if p != active_log]
        keep_others = max(0, max_sessions - 1)
        stale = others[: max(0, len(others) - keep_others)]
    else:
        stale = managed[: max(0, len(managed) - max_sessions)]
    for old_file in stale:
        with contextlib.suppress(OSError):
            old_file.unlink()


def reset_logging_state() -> None:
    """Close active frame_forge log handlers and reset module state (for isolated tests)."""
    global _CONFIGURED, _LOG_FILE_PATH, _LOGS_DIR
    root_logger = logging.getLogger("frame_forge")
    for handler in list(root_logger.handlers):
        root_logger.removeHandler(handler)
        handler.close()
    _CONFIGURED = False
    _LOG_FILE_PATH = None
    _LOGS_DIR = None


def configure_logging(
    logs_dir: Path | None = None,
    level: int | str | None = None,
    *,
    max_sessions: int = MAX_SESSION_LOGS,
) -> Path:
    """Initialize per-run session file + stderr logging once and retain the last N session logs."""
    global _CONFIGURED, _LOG_FILE_PATH, _LOGS_DIR

    target_dir = (logs_dir or _default_logs_dir()).expanduser().resolve()
    target_dir.mkdir(parents=True, exist_ok=True)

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

    if _CONFIGURED and _LOGS_DIR == target_dir and _LOG_FILE_PATH is not None and _LOG_FILE_PATH.exists():
        return _LOG_FILE_PATH

    env_session = os.environ.get(SESSION_LOG_ENV)
    log_file: Path | None = None
    if env_session:
        candidate = Path(env_session).expanduser().resolve()
        if candidate.parent == target_dir:
            log_file = candidate

    if log_file is None:
        log_file = _allocate_session_log_path(target_dir)
        os.environ[SESSION_LOG_ENV] = str(log_file)

    for handler in list(root_logger.handlers):
        root_logger.removeHandler(handler)
        handler.close()

    formatter = logging.Formatter(
        fmt="%(asctime)s.%(msecs)03d [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    file_handler = logging.FileHandler(log_file, mode="a", encoding="utf-8")
    file_handler.setFormatter(formatter)
    root_logger.addHandler(file_handler)

    stderr_handler = logging.StreamHandler(sys.stderr)
    stderr_handler.setFormatter(formatter)
    root_logger.addHandler(stderr_handler)

    _update_latest_symlink(target_dir, log_file)
    _prune_session_logs(target_dir, active_log=log_file, max_sessions=max_sessions)

    _CONFIGURED = True
    _LOG_FILE_PATH = log_file
    _LOGS_DIR = target_dir
    return log_file


def get_logger(name: str = "frame_forge") -> logging.Logger:
    """Return a child logger under 'frame_forge', ensuring logging is configured."""
    if not _CONFIGURED:
        configure_logging()
    full_name = name if name == "frame_forge" or name.startswith("frame_forge.") else f"frame_forge.{name}"
    return logging.getLogger(full_name)
