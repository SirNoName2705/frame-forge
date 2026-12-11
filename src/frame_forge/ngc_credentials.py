"""Resolve NGC credentials for provisioning and persist an optional key in .env."""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from pathlib import Path
from tempfile import NamedTemporaryFile

from frame_forge.config import NGC_KEY_ENV_VARS, AppPaths, detect_portable_root, read_dotenv_values
from frame_forge.logger import get_logger

_KEY_FORMAT = re.compile(r"[A-Za-z0-9._+/=~-]+")
_KEY_ASSIGNMENT = re.compile(r"^\s*(?:export\s+)?(?:NGC_CLI_API_KEY|NGC_API_KEY)\s*=")
_PLACEHOLDER = "your_ngc_api_key_here"
_session_key: str | None = None


def _validate_key(key: str) -> None:
    if not _KEY_FORMAT.fullmatch(key):
        raise ValueError("Enter a key without spaces, quotes or line breaks.")


def resolve_dotenv_path(paths: AppPaths) -> Path:
    """Return the Portable-First (or isolated local/XDG fallback) .env path."""
    root = paths.portable_root
    if root is not None and paths.local_dir == (root / "local").resolve():
        return root / ".env"
    return paths.presets_dir.parent / ".env"


def has_persisted_ngc_key(dotenv_path: Path) -> bool:
    """Return True if dotenv_path contains a valid non-placeholder NGC key."""
    if not dotenv_path.is_file():
        return False
    try:
        file_values = read_dotenv_values(dotenv_path)
    except (OSError, UnicodeError):
        return False
    for name in NGC_KEY_ENV_VARS:
        key = file_values.get(name)
        if key and key != _PLACEHOLDER and _KEY_FORMAT.fullmatch(key):
            return True
    return False


def set_session_ngc_key(key: str | None) -> None:
    """Set or clear the in-memory credential for the current app session."""
    global _session_key
    if key is not None:
        _validate_key(key)
    _session_key = key


def get_session_ngc_key() -> str | None:
    """Return the active session override, if any."""
    return _session_key


def resolve_ngc_keys(dotenv_path: Path | None = None) -> tuple[str, ...]:
    """Return distinct candidates in retry order, preferring the session override."""
    session_key = get_session_ngc_key()
    if session_key is not None:
        return (session_key,)

    if dotenv_path is None:
        root = detect_portable_root()
        if root is not None:
            dotenv_path = root / ".env"

    file_values = read_dotenv_values(dotenv_path) if dotenv_path and dotenv_path.is_file() else {}
    candidates: list[str] = []
    for name in NGC_KEY_ENV_VARS:
        key = os.environ.get(name) or file_values.get(name)
        if key and key != _PLACEHOLDER and _KEY_FORMAT.fullmatch(key) and key not in candidates:
            candidates.append(key)

    if len(candidates) == 2:
        get_logger("ngc_credentials").warning(
            "NGC_CLI_API_KEY and NGC_API_KEY are both set with different values; "
            "trying primary key first with automatic fallback."
        )
    return tuple(candidates)


def build_ngc_child_env(
    candidate_key: str, base_env: Mapping[str, str] | None = None
) -> dict[str, str]:
    """Build the environment for one NGC attempt with both variable names synchronized."""
    _validate_key(candidate_key)
    env = dict(os.environ if base_env is None else base_env)
    for name in NGC_KEY_ENV_VARS:
        env[name] = candidate_key
    env["NGC_CLI_FORMAT_TYPE"] = "json"
    return env


def save_persisted_ngc_key(dotenv_path: Path, key: str | None) -> None:
    """Atomically set or remove both credential assignments in a private dotenv file."""
    if key is not None:
        _validate_key(key)
    try:
        with dotenv_path.open(encoding="utf-8", newline="") as existing:
            lines = [line for line in existing if not _KEY_ASSIGNMENT.match(line)]
    except FileNotFoundError:
        if key is None:
            return
        lines = []

    dotenv_path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=dotenv_path.parent, delete=False
    ) as tmp:
        try:
            os.fchmod(tmp.fileno(), 0o600)
            tmp.writelines(lines)
            if key is not None:
                if lines and not lines[-1].endswith(("\n", "\r")):
                    tmp.write("\n")
                for name in NGC_KEY_ENV_VARS:
                    tmp.write(f"{name}={key}\n")
            tmp.flush()
            os.replace(tmp.name, dotenv_path)
        finally:
            Path(tmp.name).unlink(missing_ok=True)
