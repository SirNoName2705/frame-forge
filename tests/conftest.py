"""Pytest bootstrap isolating application settings and session logs."""

from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

import pytest

_PYTEST_LOGS_TMPDIR: Path | None = None


@pytest.fixture(scope="session", autouse=True)
def isolate_app_settings(tmp_path_factory: pytest.TempPathFactory):
    with pytest.MonkeyPatch.context() as monkeypatch:
        monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path_factory.mktemp("app-config")))
        yield


def pytest_configure(config: pytest.Config) -> None:
    del config
    global _PYTEST_LOGS_TMPDIR
    if "FRAME_FORGE_LOGS_DIR" not in os.environ:
        _PYTEST_LOGS_TMPDIR = Path(tempfile.mkdtemp(prefix="frame-forge-pytest-logs-"))
        os.environ["FRAME_FORGE_LOGS_DIR"] = str(_PYTEST_LOGS_TMPDIR)


def pytest_unconfigure(config: pytest.Config) -> None:
    del config
    global _PYTEST_LOGS_TMPDIR
    if _PYTEST_LOGS_TMPDIR is not None:
        from frame_forge.logger import reset_logging_state

        reset_logging_state()
        shutil.rmtree(_PYTEST_LOGS_TMPDIR, ignore_errors=True)
        _PYTEST_LOGS_TMPDIR = None
