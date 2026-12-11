import os
import subprocess
import sys
from pathlib import Path


def test_setup_credentials_and_read_only_verify(tmp_path):
    setup = Path(__file__).resolve().parents[2] / "scripts/native_install.py"
    dest = tmp_path / "runtime"
    config = tmp_path / "credentials.env"
    primary, alternate = "test-primary-key", "test-alternate-key"
    config.write_text(
        f"NGC_CLI_API_KEY='{primary}'\nNGC_API_KEY='{alternate}'\nFRAME_FORGE_LOCAL_DIR='{dest}'\n"
    )
    ngc = tmp_path / "ngc"
    ngc.write_text(
        '#!/bin/sh\ntest "$NGC_API_KEY" = "$NGC_CLI_API_KEY" || exit 2\n'
        'echo "$NGC_API_KEY" >> "$ATTEMPTS"\necho "401 Unauthorized $NGC_API_KEY" >&2\nexit 1\n'
    )
    ngc.chmod(0o755)
    attempts = tmp_path / "attempts"
    env = {"PATH": f"{tmp_path}:{os.environ['PATH']}", "ATTEMPTS": str(attempts)}

    # Exercise the command on machines without a GPU, replacing only the CUDA probe.
    runner = (
        "import runpy,sys; script=sys.argv.pop(1); m=runpy.run_path(script); "
        "m['main'].__globals__['gpu_sm']=lambda index:'89'; "
        "\ntry: m['main']()\nexcept ValueError as exc: sys.exit(str(exc))"
    )

    def run(*args):
        return subprocess.run(
            [sys.executable, "-c", runner, setup, "--env-file", config, *args],
            check=False, env=env, text=True, capture_output=True,
        )

    assert run("--bad-option").returncode
    result = run("--verify")
    assert result.returncode and "libVideoFXLocal" in result.stderr
    assert not dest.exists() and not attempts.exists()
    result = run()
    assert result.returncode and "--accept-nvidia-eula" in result.stderr
    assert not attempts.exists()
    result = run("--accept-nvidia-eula")
    assert result.returncode and "NGC request failed" in result.stderr
    assert attempts.read_text().splitlines() == [primary, alternate]
    for key in (primary, alternate):
        assert key not in result.stdout + result.stderr
