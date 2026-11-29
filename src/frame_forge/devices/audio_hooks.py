"""Optional EasyEffects (native or Flatpak) and PipeWire/WirePlumber audio hooks."""

from __future__ import annotations

import re
import shutil
import subprocess
from dataclasses import dataclass

from frame_forge.logger import get_logger
from frame_forge.presets import AudioHookSettings

log = get_logger("devices.audio_hooks")

FLATPAK_EASYEFFECTS_ID = "com.github.wwmm.easyeffects"


@dataclass(frozen=True, slots=True)
class AudioNode:
    """Discovered PipeWire/WirePlumber sink or source."""

    node_id: int
    name: str
    is_default: bool


def resolve_easyeffects_cmd() -> list[str] | None:
    """Resolve native 'easyeffects' binary or system Flatpak command."""
    native = shutil.which("easyeffects")
    if native:
        return [native]

    flatpak = shutil.which("flatpak")
    if not flatpak:
        return None

    try:
        res = subprocess.run(
            [flatpak, "info", FLATPAK_EASYEFFECTS_ID],
            capture_output=True,
            text=True,
            timeout=3.0,
            check=False,
        )
        if res.returncode == 0:
            return [flatpak, "run", FLATPAK_EASYEFFECTS_ID]
    except (OSError, subprocess.SubprocessError) as exc:
        log.debug("Flatpak EasyEffects check failed: %s", exc)
    return None


def list_easyeffects_presets() -> tuple[list[str], list[str]]:
    """Return (output_presets, input_presets) discovered from EasyEffects."""
    base_cmd = resolve_easyeffects_cmd()
    if base_cmd is None:
        return ([], [])

    try:
        res = subprocess.run(
            [*base_cmd, "-p"],
            capture_output=True,
            text=True,
            timeout=5.0,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        log.warning("Failed to list EasyEffects presets: %s", exc)
        return ([], [])

    output_presets: list[str] = []
    input_presets: list[str] = []
    section: str | None = None

    for raw_line in (res.stdout + "\n" + res.stderr).splitlines():
        line = raw_line.strip()
        if not line:
            continue
        lower = line.lower()
        if lower.startswith("output presets"):
            section = "output"
            after = line.split(":", 1)[1].strip() if ":" in line else ""
            if after:
                output_presets.extend(p.strip() for p in after.split(",") if p.strip())
            continue
        if lower.startswith("input presets"):
            section = "input"
            after = line.split(":", 1)[1].strip() if ":" in line else ""
            if after:
                input_presets.extend(p.strip() for p in after.split(",") if p.strip())
            continue
        if section == "output":
            output_presets.extend(p.strip() for p in line.split(",") if p.strip())
        elif section == "input":
            input_presets.extend(p.strip() for p in line.split(",") if p.strip())

    return (output_presets, input_presets)


def load_easyeffects_preset(preset_name: str) -> bool:
    """Activate an EasyEffects preset by name."""
    clean = preset_name.strip()
    if not clean:
        return False
    base_cmd = resolve_easyeffects_cmd()
    if base_cmd is None:
        log.warning("EasyEffects is not available; cannot load preset '%s'", clean)
        return False

    try:
        res = subprocess.run(
            [*base_cmd, "-l", clean],
            capture_output=True,
            text=True,
            timeout=5.0,
            check=False,
        )
        if res.returncode == 0:
            log.info("Loaded EasyEffects preset '%s'", clean)
            return True
        log.warning("EasyEffects -l '%s' exited with %d: %s", clean, res.returncode, res.stderr.strip())
    except (OSError, subprocess.SubprocessError) as exc:
        log.warning("Failed to run EasyEffects -l '%s': %s", clean, exc)
    return False


def list_pipewire_devices() -> tuple[list[AudioNode], list[AudioNode]]:
    """Parse `wpctl status` and return (sinks, sources)."""
    wpctl = shutil.which("wpctl")
    if not wpctl:
        return ([], [])

    try:
        res = subprocess.run(
            [wpctl, "status"],
            capture_output=True,
            text=True,
            timeout=3.0,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        log.warning("wpctl status failed: %s", exc)
        return ([], [])

    sinks: list[AudioNode] = []
    sources: list[AudioNode] = []
    in_audio = False
    subsection: str | None = None
    node_pattern = re.compile(r"^(\*?)\s*(\d+)\.\s+(.+?)(?:\s+\[vol:.*\])?$")

    for raw_line in res.stdout.splitlines():
        stripped = raw_line.strip()
        if stripped.startswith("Audio"):
            in_audio = True
            subsection = None
            continue
        if in_audio and stripped.startswith(("Video", "Settings")):
            break
        if not in_audio:
            continue

        clean = re.sub(r"^[│├└─\s]+", "", raw_line).strip()
        if clean.startswith("Sinks:"):
            subsection = "sinks"
            continue
        if clean.startswith("Sources:"):
            subsection = "sources"
            continue
        if clean.endswith(":") and clean not in {"Sinks:", "Sources:"}:
            subsection = None
            continue

        if subsection in {"sinks", "sources"}:
            match = node_pattern.match(clean)
            if match:
                is_default = match.group(1) == "*"
                node_id = int(match.group(2))
                name = match.group(3).strip()
                node = AudioNode(node_id=node_id, name=name, is_default=is_default)
                if subsection == "sinks":
                    sinks.append(node)
                else:
                    sources.append(node)

    return (sinks, sources)


def set_default_pipewire_device(target: str | int, kind: str = "source") -> bool:
    """Set PipeWire default source or sink by numeric ID or case-insensitive name substring."""
    wpctl = shutil.which("wpctl")
    if not wpctl:
        log.warning("wpctl not found; cannot set default %s '%s'", kind, target)
        return False

    node_id: int | None = None
    if isinstance(target, int) or str(target).strip().isdigit():
        node_id = int(str(target).strip())
    else:
        needle = str(target).strip().lower()
        if not needle:
            return False
        sinks, sources = list_pipewire_devices()
        candidates = sinks if kind == "sink" else sources
        for node in candidates:
            if needle in node.name.lower():
                node_id = node.node_id
                break

    if node_id is None:
        log.warning("No matching PipeWire %s found for '%s'", kind, target)
        return False

    try:
        res = subprocess.run(
            [wpctl, "set-default", str(node_id)],
            capture_output=True,
            text=True,
            timeout=3.0,
            check=False,
        )
        if res.returncode == 0:
            log.info("Set PipeWire default %s to node %d (%s)", kind, node_id, target)
            return True
        log.warning("wpctl set-default %d failed: %s", node_id, res.stderr.strip())
    except (OSError, subprocess.SubprocessError) as exc:
        log.warning("Failed to run wpctl set-default %d: %s", node_id, exc)
    return False


def apply_audio_hooks(hooks: AudioHookSettings) -> None:
    """Apply optional EasyEffects and PipeWire hooks configured on a preset."""
    if hooks.switch_easyeffects:
        if hooks.easyeffects_output_preset:
            load_easyeffects_preset(hooks.easyeffects_output_preset)
        if hooks.easyeffects_input_preset:
            load_easyeffects_preset(hooks.easyeffects_input_preset)

    if hooks.switch_default_devices:
        if hooks.default_audio_sink:
            set_default_pipewire_device(hooks.default_audio_sink, kind="sink")
        if hooks.default_audio_source:
            set_default_pipewire_device(hooks.default_audio_source, kind="source")
