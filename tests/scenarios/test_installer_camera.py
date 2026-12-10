"""Exercise the standalone installer with isolated camera state and a host terminal."""

import os
import subprocess
from pathlib import Path

import pytest

INSTALLER = Path(__file__).resolve().parents[2] / "install.sh"


def test_camera_only_reuses_requested_device_when_several_exist(tmp_path):
    sysfs = tmp_path / "sys"
    dev = tmp_path / "dev"
    dev.mkdir()
    for number, name in [(10, "Frame Forge Camera"), (942, "Other loopback")]:
        device = f"video{number}"
        sys_device = sysfs / device
        sys_device.mkdir(parents=True)
        (sys_device / "format").touch()
        (sys_device / "max_openers").touch()
        (sys_device / "name").write_text(name + "\n")
        (dev / device).symlink_to("/dev/null")

    # Keep argument validation intact and redirect host device discovery into the fixture.
    contents = INSTALLER.read_text().replace("/sys/devices/virtual/video4linux", "./sys")
    contents = contents.replace("/dev/${sys##*/}", "./dev/${sys##*/}")
    contents = contents.replace('[[ $candidate == "$requested_camera" ]]', '[[ $candidate == ".$requested_camera" ]]')
    installer = tmp_path / "install.sh"
    installer.write_text(contents)
    result = subprocess.run(
        ["bash", str(installer), "--camera-only", "/dev/video942"],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        cwd=tmp_path,
        env=os.environ | {"FRAME_FORGE_VCAM_DEVICE": "./dev/video10"},
        text=True,
        timeout=10,
        check=True,
    )
    assert result.stdout == "Virtual camera: ./dev/video942\n"


@pytest.mark.parametrize("module_state", ["installed", "missing", "loaded"])
def test_camera_only_stream_prompts_on_terminal(tmp_path, module_state):
    log = tmp_path / "commands"
    # Replace host operations only. The Bash entry point, device selection, and prompts are real.
    mocks = r"""
find_camera() {
    if [[ -f $HOST_TEST_LOG ]] && [[ $(<"$HOST_TEST_LOG") == *"$HOST_TEST_SETUP_COMMAND"* ]]; then
        camera=/dev/null
    fi
}
modinfo() { [[ $HOST_TEST_MODULE_AVAILABLE == yes ]]; }
apt-get() { return 99; }
v4l2loopback-ctl() { return 99; }
udevadm() { :; }
as_root() {
    printf '%s\n' "$*" >>"$HOST_TEST_LOG"
    if [[ $1 == tee ]]; then cat >/dev/null; fi
}
"""
    contents = INSTALLER.read_text()
    contents = contents.replace("/sys/module/v4l2loopback", "./module-loaded")
    contents = contents.replace("\nmain() {", f"\n{mocks}\nmain() {{", 1)
    (tmp_path / "install.sh").write_text(contents)
    if module_state == "loaded":
        (tmp_path / "module-loaded").mkdir()
        setup_command = "v4l2loopback-ctl add -n Frame Forge Camera -x 1 /dev/video942"
        setup_prompt = "Add /dev/video942 to the running v4l2loopback module"
    else:
        setup_command = "modprobe v4l2loopback devices=1 video_nr=942"
        setup_prompt = "Load v4l2loopback and configure /dev/video942"
    result = subprocess.run(
        ["script", "-qec", "cat install.sh | bash -s -- --camera-only /dev/video942", "/dev/null"],
        input="y\ny\n" if module_state == "missing" else "y\n",
        capture_output=True,
        cwd=tmp_path,
        env=os.environ | {
            "HOST_TEST_LOG": str(log),
            "HOST_TEST_MODULE_AVAILABLE": "no" if module_state == "missing" else "yes",
            "HOST_TEST_SETUP_COMMAND": setup_command,
            "XDG_DATA_HOME": str(tmp_path / "data"),
            "XDG_CONFIG_HOME": str(tmp_path / "config"),
        },
        text=True,
        timeout=10,
        check=True,
    )
    commands = log.read_text()
    assert "Virtual camera: /dev/null" in result.stdout
    assert setup_prompt in result.stdout
    assert setup_command in commands
    assert ("apt-get install" in commands) == (module_state == "missing")
    assert not (tmp_path / "data").exists()
    assert not (tmp_path / "config").exists()
    if module_state == "missing":
        assert result.stdout.index("kernel module is missing") < result.stdout.index(setup_prompt)


def test_camera_only_stream_reports_missing_terminal(tmp_path):
    result = subprocess.run(
        ["bash", "-s", "--", "--camera-only"],
        input=INSTALLER.read_text(),
        capture_output=True,
        cwd=tmp_path,
        start_new_session=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert result.returncode == 1
    assert "Run this command from a terminal on the Linux host." in result.stderr
