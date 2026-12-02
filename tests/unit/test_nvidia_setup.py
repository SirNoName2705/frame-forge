import os
import subprocess
from pathlib import Path


def test_setup_credentials_and_read_only_verify(tmp_path):
    setup = Path(__file__).resolve().parents[2] / "scripts/setup_nvidia_local.sh"
    gpu_probe = tmp_path / "python3"
    gpu_probe.write_text("#!/bin/sh\ncat >/dev/null\necho 8.9\n")
    gpu_probe.chmod(0o755)
    key = "test-key-kept-out-of-output"
    dest = tmp_path / "runtime"
    config = tmp_path / "credentials.env"
    config.write_text(f"NGC_API_KEY='{key}'\nFRAME_FORGE_LOCAL_DIR='{dest}'\n")
    docker = tmp_path / "docker"
    docker.write_text(
        "#!/bin/sh\n"
        'test "$1" = info && exit 0\n'
        'test "$3 $4 $5 $6 $7" = \'login nvcr.io -u $oauthtoken --password-stdin\' || exit 2\n'
        'cat > "$LOGIN_INPUT"\ncat "$LOGIN_INPUT" >&2\nexit 1\n'
    )
    docker.chmod(0o755)
    login_input = tmp_path / "login-input"
    env = {"PATH": f"{tmp_path}:{os.environ['PATH']}", "LOGIN_INPUT": str(login_input)}

    def run(*args):
        return subprocess.run(
            [setup, "--env-file", config, *args], check=False, env=env, text=True, capture_output=True
        )

    assert run("--bad-option").returncode
    result = run("--verify")
    assert result.returncode and "relight_nthframe_perf_89" in result.stderr
    assert not dest.exists() and not login_input.exists()
    result = run()
    assert result.returncode and "NGC login failed" in result.stderr
    assert login_input.read_text().strip() == key
    assert key not in result.stdout + result.stderr and not dest.exists()
