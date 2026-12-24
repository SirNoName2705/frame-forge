"""One-shot detection of black bands in a Pre-Crop input frame."""

import numpy as np


def black_borders(frame: np.ndarray) -> dict[str, int] | None:
    """Return confident rectangular margins, or leave the current crop alone."""
    height, width = frame.shape[:2]
    if min(height, width) < 16:
        return None

    # A saturated dark color should not count as a black bar.
    intensity = frame.max(axis=2)
    dark = intensity <= 12
    bright = intensity >= 28
    if bright[height // 4:height * 3 // 4, width // 4:width * 3 // 4].mean() < 0.2:
        return None  # Black fade or insufficient visible content.

    def band(lines: np.ndarray) -> int:
        middle = lines[:, lines.shape[1] // 4:lines.shape[1] * 3 // 4]
        content = np.flatnonzero(middle.mean(axis=1) < 0.98)
        return int(content[0]) if content.size else len(lines)

    top, bottom = band(dark), band(dark[::-1])
    left, right = band(dark.T), band(dark.T[::-1])
    if not any((top, bottom, left, right)):
        return None
    if any(value and (value < 3 or value > length * 0.3)
           for value, length in ((top, height), (bottom, height), (left, width), (right, width))):
        return None

    y, x = height - bottom, width - right
    checks = (
        (top, dark[:top, left:x], bright[top:top + 2, left:x]),
        (bottom, dark[y:, left:x], bright[y - 2:y, left:x]),
        (left, dark[top:y, :left], bright[top:y, left:left + 2]),
        (right, dark[top:y, x:], bright[top:y, x - 2:x]),
    )
    if any(value and (border.mean() < 0.98 or edge.mean() < 0.7) for value, border, edge in checks):
        return None
    return {"left": left, "top": top, "right": right, "bottom": bottom}
