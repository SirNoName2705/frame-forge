"""Redaction for diagnostics from NVIDIA vendor tools."""

import re
from collections.abc import Sequence

_ANSI_COLOR = re.compile(r"\x1b\[[0-9;]*m")
_URL = re.compile(r"""(?i)https?://[^\s<>"']+""")
_TOKEN = re.compile(r"(?i)\b(?:nvapi-[\w-]+|eyJ[\w-]+\.[\w-]+\.[\w-]+)")
_CREDENTIAL_LINE = re.compile(
    r"(?i)(?:\b(?:bearer|basic)\s+\S|authorization\s*[:=]|"
    r"""(?:token|api[_-]?key|password|signature|credential)["']?\s*[:=])"""
)


def safe_ngc_output(line: str, keys: Sequence[str]) -> str:
    """Clean one vendor output line before exposing it to any logging handler."""
    line = _ANSI_COLOR.sub("", line)
    for key in sorted(keys, key=len, reverse=True):
        if key:
            line = line.replace(key, "[redacted]")
    line = _URL.sub("[URL redacted]", line.replace(r"\/", "/"))
    if _CREDENTIAL_LINE.search(line):
        return "[credential line redacted]"
    return _TOKEN.sub("[redacted]", line)
