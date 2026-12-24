"""Optional EasyEffects (native or Flatpak) and PipeWire/WirePlumber audio hooks."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
import time
from dataclasses import dataclass, replace

from frame_forge.logger import get_logger
from frame_forge.presets import AudioHookSettings

log = get_logger("devices.audio_hooks")

FLATPAK_EASYEFFECTS_ID = "com.github.wwmm.easyeffects"
_INDEXED_PRESET_RE = re.compile(r"^\d+\t+(.*)$")
_NODE_PREFIX_RE = re.compile(r"^(\d+)\s*:\s*(.+)$")
_HOOK_LOCK = threading.Lock()
_DIAGNOSTIC_PREFIXES = (
    "detected locale ",
    "which is not utf-8",
    "qt depends on a utf-8 locale",
    "and has switched to ",
    "if this causes problems",
    "reconfigure your locale",
    "for more information",
    "warning:",
    "** (",
)


def run_pactl(*args: str) -> str:
    """Issue a bounded command against the local PipeWire-Pulse server."""
    try:
        result = subprocess.run(
            ["pactl", *args], capture_output=True, text=True, timeout=2, check=True,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        detail = getattr(exc, "stderr", None) or str(exc)
        raise RuntimeError(f"PipeWire-Pulse {args[0]} failed: {detail.strip()}") from exc
    return result.stdout.strip()


def pulse_list(kind: str) -> list[dict]:
    try:
        return json.loads(run_pactl("--format=json", "list", kind))
    except ValueError as exc:
        raise RuntimeError(f"Invalid PipeWire-Pulse {kind} response") from exc


@dataclass(frozen=True, slots=True)
class AudioNode:
    """Discovered PipeWire/WirePlumber sink or source."""

    node_id: int
    name: str
    is_default: bool
    target_name: str = ""


def utf8_subprocess_env() -> dict[str, str]:
    """Return a UTF-8 clean environment for Qt/GLib/PipeWire child CLI processes."""
    env = os.environ.copy()
    for key in ("LC_ALL", "LANG"):
        if env.get(key) in {"C", "POSIX"}:
            env[key] = "C.UTF-8"
    if "LC_ALL" not in env and "LANG" not in env:
        env["LC_ALL"] = "C.UTF-8"
    return env


def clean_easyeffects_preset_name(raw: str) -> str:
    """Strip EasyEffects 8.x numeric '<N>\\t' list prefixes from a preset name."""
    stripped = raw.strip()
    match = _INDEXED_PRESET_RE.match(stripped)
    if match:
        return match.group(1).strip()
    return stripped


def clean_pipewire_device_label(raw: str) -> str:
    """Strip legacy '<node_id>: ' UI prefix from a saved PipeWire device label if present."""
    stripped = raw.strip()
    match = _NODE_PREFIX_RE.match(stripped)
    if match:
        return match.group(2).strip()
    return stripped


def is_internal_audio_node(label: str) -> bool:
    name = clean_pipewire_device_label(label).casefold()
    return bool(re.search(r"easy[ _-]*effects[ _-]*(sink|source)|audio/(?:sink|source)/(?:internal|virtual)", name)
                or name == "internal")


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
            env=utf8_subprocess_env(),
            timeout=3.0,
            check=False,
        )
        if res.returncode == 0:
            return [flatpak, "run", FLATPAK_EASYEFFECTS_ID]
    except (OSError, subprocess.SubprocessError) as exc:
        log.debug("Flatpak EasyEffects check failed: %s", exc)
    return None


def _is_diagnostic_line(line: str) -> bool:
    lower = line.strip().lower()
    return any(lower.startswith(prefix) for prefix in _DIAGNOSTIC_PREFIXES)


def parse_easyeffects_presets_output(stdout: str) -> tuple[list[str], list[str]]:
    """Parse EasyEffects `-p` stdout (both 8.x `<N>\\tName` lines and legacy comma lists)."""
    output_presets: list[str] = []
    input_presets: list[str] = []
    section: str | None = None

    def _append_items(target: list[str], raw_chunk: str) -> None:
        stripped = raw_chunk.strip()
        if not stripped or _is_diagnostic_line(stripped):
            return
        # EasyEffects 8.x outputs one `<index>\t<preset_name>` per line (name itself may contain commas)
        idx_match = _INDEXED_PRESET_RE.match(stripped)
        if idx_match:
            name = idx_match.group(1).strip()
            if name and not _is_diagnostic_line(name) and name not in target:
                target.append(name)
            return
        for part in stripped.split(","):
            cleaned = clean_easyeffects_preset_name(part)
            if cleaned and not _is_diagnostic_line(cleaned) and cleaned not in target:
                target.append(cleaned)

    for raw_line in stdout.splitlines():
        line = raw_line.strip()
        if not line or _is_diagnostic_line(line):
            continue
        lower = line.lower()
        if lower.startswith("output presets"):
            section = "output"
            after = line.split(":", 1)[1].strip() if ":" in line else ""
            if after:
                _append_items(output_presets, after)
            continue
        if lower.startswith("input presets"):
            section = "input"
            after = line.split(":", 1)[1].strip() if ":" in line else ""
            if after:
                _append_items(input_presets, after)
            continue
        if section == "output":
            _append_items(output_presets, line)
        elif section == "input":
            _append_items(input_presets, line)

    return (output_presets, input_presets)


def list_easyeffects_presets() -> tuple[list[str], list[str]]:
    """Return (output_presets, input_presets) discovered from EasyEffects stdout."""
    base_cmd = resolve_easyeffects_cmd()
    if base_cmd is None:
        return ([], [])

    try:
        res = subprocess.run(
            [*base_cmd, "-p"],
            capture_output=True,
            text=True,
            env=utf8_subprocess_env(),
            timeout=5.0,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        log.warning("Failed to list EasyEffects presets: %s", exc)
        return ([], [])

    return parse_easyeffects_presets_output(res.stdout)


def load_easyeffects_preset(preset_name: str) -> bool:
    """Activate an EasyEffects preset by name."""
    clean = clean_easyeffects_preset_name(preset_name)
    if not clean or _is_diagnostic_line(clean):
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
            env=utf8_subprocess_env(),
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


def parse_wpctl_status_output(stdout: str) -> tuple[list[AudioNode], list[AudioNode]]:
    """Parse `wpctl status` output into (sinks, sources)."""
    sinks: list[AudioNode] = []
    sources: list[AudioNode] = []
    in_audio = False
    subsection: str | None = None
    node_pattern = re.compile(r"^(\*?)\s*(\d+)\.\s+(.+?)(?:\s+\[vol:[^\]]*\])?$")

    for raw_line in stdout.splitlines():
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
                if is_internal_audio_node(name):
                    continue
                node = AudioNode(node_id=node_id, name=name, is_default=is_default)
                if subsection == "sinks":
                    sinks.append(node)
                else:
                    sources.append(node)

    return (sinks, sources)


def list_pipewire_devices() -> tuple[list[AudioNode], list[AudioNode]]:
    """Run `wpctl status` and return (sinks, sources)."""
    wpctl = shutil.which("wpctl")
    if not wpctl:
        return ([], [])

    try:
        res = subprocess.run(
            [wpctl, "status"],
            capture_output=True,
            text=True,
            env=utf8_subprocess_env(),
            timeout=3.0,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        log.warning("wpctl status failed: %s", exc)
        return ([], [])

    sinks, sources = parse_wpctl_status_output(res.stdout)
    # wpctl status can show only a friendly label, hiding the media class.
    def hardware_nodes(nodes: list[AudioNode]) -> list[AudioNode]:
        hardware = []
        for node in nodes:
            try:
                details = subprocess.run(
                    [wpctl, "inspect", str(node.node_id)], capture_output=True, text=True,
                    env=utf8_subprocess_env(), timeout=3, check=True,
                )
            except (OSError, subprocess.SubprocessError) as exc:
                log.debug("Cannot inspect PipeWire node %d: %s", node.node_id, exc)
                continue
            props = dict(re.findall(r'^\s*\*?\s*([\w.]+) = "([^"\n]*)"', details.stdout, re.MULTILINE))
            target = props.get("node.name", "")
            if (target and not is_internal_audio_node(target)
                    and not is_internal_audio_node(props.get("media.class", ""))
                    and props.get("node.virtual") != "true"):
                hardware.append(replace(node, target_name=target))
        return hardware

    return hardware_nodes(sinks), hardware_nodes(sources)


def resolve_pipewire_node_id(
    target: str | int,
    kind: str = "source",
    candidates: list[AudioNode] | None = None,
) -> int | None:
    """Resolve a PipeWire sink/source target (ID, 'ID: Name', or Name) to its live node_id."""
    raw = str(target).strip()
    if not raw or is_internal_audio_node(raw):
        return None

    if candidates is None:
        sinks, sources = list_pipewire_devices()
        candidates = sinks if kind == "sink" else sources
    if raw.isdigit():
        return next((node.node_id for node in candidates if node.node_id == int(raw)), None)

    prefix_id: int | None = None
    name_part = raw
    pref_match = _NODE_PREFIX_RE.match(raw)
    if pref_match:
        prefix_id = int(pref_match.group(1))
        name_part = pref_match.group(2).strip()

    needle = name_part.lower()
    if needle:
        # 1. Exact device name match (survives PipeWire node_id renumbering across USB replugs/reboots)
        for node in candidates:
            if node.name.lower() == needle:
                return node.node_id
        # 2. Substring device name match
        for node in candidates:
            if needle in node.name.lower():
                return node.node_id

    # 3. Fallback to numeric prefix ID if still present in current PipeWire graph
    if prefix_id is not None:
        for node in candidates:
            if node.node_id == prefix_id:
                return node.node_id

    return None


def set_default_pipewire_device(target: str | int, kind: str = "source") -> bool:
    """Set PipeWire default source or sink by numeric ID, 'ID: Name', or name substring."""
    wpctl = shutil.which("wpctl")
    if not wpctl:
        log.warning("wpctl not found; cannot set default %s '%s'", kind, target)
        return False

    node_id = resolve_pipewire_node_id(target, kind=kind)
    if node_id is None:
        log.warning("No matching PipeWire %s found for '%s'", kind, target)
        return False

    try:
        res = subprocess.run(
            [wpctl, "set-default", str(node_id)],
            capture_output=True,
            text=True,
            env=utf8_subprocess_env(),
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
    with _HOOK_LOCK:
        settle = False
        if hooks.switch_default_devices:
            for kind, device in (("sink", hooks.default_audio_sink), ("source", hooks.default_audio_source)):
                if device:
                    settle |= set_default_pipewire_device(device, kind=kind)
        if not hooks.switch_easyeffects:
            return
        presets = {"output": hooks.easyeffects_output_preset.strip(), "input": hooks.easyeffects_input_preset.strip()}
        if not any(presets.values()):
            return
        cmd = resolve_easyeffects_cmd()
        if cmd is None:
            return
        current = {}
        try:
            res = subprocess.run([*cmd, "-s"], capture_output=True, text=True,
                                 env=utf8_subprocess_env(), timeout=3, check=True)
            for line in res.stdout.splitlines():
                kind, _, name = line.partition(":")
                current[kind.strip().lower()] = name.strip()
        except (OSError, subprocess.SubprocessError) as exc:
            log.debug("Cannot query current EasyEffects presets: %s", exc)
        for kind, name in presets.items():
            if name and current.get(kind) != name:
                if settle:
                    time.sleep(0.15)
                load_easyeffects_preset(name)
                settle = True
