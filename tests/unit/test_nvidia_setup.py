import os
import runpy
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

SETUP = Path(__file__).resolve().parents[2] / "scripts/native_install.py"


def test_setup_credentials_and_read_only_verify(tmp_path):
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
            [sys.executable, "-c", runner, SETUP, "--env-file", config, *args],
            check=False, env=env, text=True, capture_output=True,
        )

    assert run("--bad-option").returncode
    for kind, feature in (
        ("ar", "nvarlipsync"), ("afx", "speaker_focus"), ("vfx", "nvvfxartifactreduction"),
    ):
        for flags in (
            ("--cores", kind, f"--{kind}-features", feature),
            ("--verify", "--scope", f"{kind}:{feature}"),
        ):
            result = run(*flags)
            assert result.returncode and f"feature not offered by Frame Forge: {feature!r}" in result.stderr
    assert not dest.exists() and not attempts.exists()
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


def test_native_installer_filters_vendor_inventory_and_installs_dependencies(tmp_path, monkeypatch):
    script = runpy.run_path(str(SETUP))
    provision = script["provision"]
    installer = provision.__globals__
    calls = []
    listings = {
        "vfxsdk": ("nvvfxartifactreduction", "nvvfxtransfer", "nvvfxaigsrelighting",
                   "nvvfxbackgroundblur", "nvvfxrelighting", "nvvfxvideoframegeneration"),
        "arsdk": ("nvarbodyposeestimation", "nvarfaceexpressions", "nvarlipsync",
                  "nvargazeredirection", "nvarfaceboxdetection", "nvarlandmarkdetection"),
    }

    def list_features(command, keys, work):
        assert "--list-features" in command
        sdk = command[1].parents[1]
        return "".join(f"  ✓ {feature}  1.0\n" for feature in listings[sdk.name])

    monkeypatch.setitem(installer, "gpu_sm", lambda gpu: "89")
    monkeypatch.setitem(installer, "core_missing", lambda *args: [])
    monkeypatch.setitem(installer, "authenticated", list_features)
    monkeypatch.setitem(installer, "feature_ready", lambda *args: True)
    monkeypatch.setitem(installer, "hdrs", lambda *args: None)
    monkeypatch.setitem(installer, "install_feature", lambda kind, sdk, source, name, *args: calls.append(name))
    for family in listings:
        (tmp_path / family / "features").mkdir(parents=True)
    shim = tmp_path / "shim/libosrelease_shim.so"
    shim.parent.mkdir()
    shim.write_text("test")

    args = SimpleNamespace(cores="vfx,ar", scope="all", vfx_features="all", ar_features="all",
                           accept_nvidia_eula=True)
    selected = {family: script["select_features"](family, "all") for family in ("vfx", "ar")}
    provision(args, selected, {}, [], tmp_path, tmp_path)
    expected_order = [
        "nvvfxgreenscreen", "nvvfxbackgroundblur", "nvvfxrelighting", "nvvfxvideoframegeneration",
        "nvarfaceboxdetection", "nvarlandmarkdetection", "nvargazeredirection",
    ]
    assert calls == expected_order
    for family, listing in listings.items():
        manifest = tmp_path / family / "features/.available"
        assert set(manifest.read_text().splitlines()) == set(listing) & set(selected[family.removesuffix("sdk")])
        manifest.write_text("\n".join(listing))

    calls.clear()
    monkeypatch.setitem(installer, "feature_ready", lambda sdk, name, sm: calls.append(name) or True)
    provision(args, selected, {}, [], tmp_path, None)
    assert calls == expected_order
