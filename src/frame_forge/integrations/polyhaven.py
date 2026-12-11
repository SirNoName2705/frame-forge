"""Synchronous Poly Haven CC0 HDRI metadata & download client.

Complies with the Poly Haven Public API Terms of Service:
- Explicit application `User-Agent` header on every HTTP request.
- Direct on-demand asset lookup without background polling.
- Permanent local storage with MD5 + byte-length verification for offline reuse.
"""

from __future__ import annotations

import hashlib
import json
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from frame_forge.logger import get_logger
from frame_forge.presets import POLYHAVEN_HDR_MANIFEST, RELIGHT_HDR_CHOICES

log = get_logger("integrations.polyhaven")

POLYHAVEN_USER_AGENT = "FrameForge/0.1.0 (+https://github.com/SirNoName2705/frame-forge)"
POLYHAVEN_API_BASE = "https://api.polyhaven.com"
POLYHAVEN_DL_PREFIX = "https://dl.polyhaven.org/"
SUPPORTED_HDRI_RESOLUTIONS: tuple[str, ...] = ("1k", "2k", "4k")
MAX_HDRI_DOWNLOAD_BYTES = 128 * 1024 * 1024

_ASSET_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,79}$")
_MD5_RE = re.compile(r"^[0-9a-f]{32}$")
_FILE_STEM_RES_RE = re.compile(r"^([a-z0-9][a-z0-9_-]*?)_(1k|2k|4k|8k|16k)$", re.IGNORECASE)
_BUILTIN_1K_ALIASES: dict[str, str] = {
    "glasshouse_interior": "glasshouse",
    "cobblestone_street_night": "street_night",
}


class PolyHavenError(RuntimeError):
    """Raised when Poly Haven input validation, API lookup, or HDRI verification fails."""


@dataclass(frozen=True, slots=True)
class PolyHavenHdriOffer:
    """Validated Poly Haven HDRI download offer returned before user confirmation."""

    asset_id: str
    choice_slug: str
    name: str
    resolution: str
    filename: str
    url: str
    size_bytes: int
    md5: str

    @property
    def display_label(self) -> str:
        return f"{self.name} ({self.resolution.upper()})"

    @property
    def size_mib(self) -> float:
        return self.size_bytes / (1024.0 * 1024.0)


def parse_polyhaven_asset_id(raw_input: str) -> str:
    """Extract and validate a Poly Haven asset slug from an ID or polyhaven.com URL."""
    candidate = str(raw_input or "").strip()
    if not candidate:
        raise PolyHavenError("Empty Poly Haven asset ID or URL.")

    if "://" in candidate or candidate.lower().startswith(("polyhaven.com/", "www.polyhaven.com/", "dl.polyhaven.org/")):
        normalized_url = candidate if "://" in candidate else f"https://{candidate}"
        parsed = urlparse(normalized_url)
        host = (parsed.hostname or "").lower()
        if host not in {"polyhaven.com", "www.polyhaven.com", "dl.polyhaven.org", "api.polyhaven.com"}:
            raise PolyHavenError(f"Unsupported host '{host}'. Expected a polyhaven.com link or asset ID.")
        parts = [seg for seg in PurePosixPath(parsed.path).parts if seg not in {"", "/"}]
        if not parts:
            raise PolyHavenError("URL does not contain a Poly Haven asset ID.")
        if "a" in parts:
            idx = parts.index("a")
            if idx + 1 >= len(parts):
                raise PolyHavenError("Poly Haven link '/a/' is missing the asset ID.")
            candidate = parts[idx + 1]
        else:
            last = parts[-1]
            for ext in (".hdr", ".exr"):
                if last.lower().endswith(ext):
                    last = last[: -len(ext)]
                    break
            stem_match = _FILE_STEM_RES_RE.match(last)
            candidate = stem_match.group(1) if stem_match else last

    slug = candidate.strip().strip("/").lower()
    if not _ASSET_ID_RE.match(slug):
        raise PolyHavenError(
            f"Invalid Poly Haven asset ID '{candidate}'. Use lowercase letters, digits, '_' or '-' (e.g. studio_small_09)."
        )
    return slug


def _choice_slug_for(asset_id: str, resolution: str) -> str:
    if resolution == "1k" and asset_id in _BUILTIN_1K_ALIASES:
        return _BUILTIN_1K_ALIASES[asset_id]
    return asset_id if resolution == "1k" else f"{asset_id}_{resolution}"


def _get_json(url: str, *, timeout: float) -> dict:
    req = Request(
        url,
        headers={
            "User-Agent": POLYHAVEN_USER_AGENT,
            "Accept": "application/json",
        },
    )
    try:
        with urlopen(req, timeout=timeout) as response:
            payload = response.read().decode("utf-8")
    except HTTPError as exc:
        if exc.code == 404:
            raise PolyHavenError("Asset not found on Poly Haven (HTTP 404).") from exc
        raise PolyHavenError(f"Poly Haven API returned HTTP {exc.code}.") from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise PolyHavenError(f"Could not reach Poly Haven API: {exc}") from exc

    try:
        parsed = json.loads(payload)
    except ValueError as exc:
        raise PolyHavenError("Invalid JSON response from Poly Haven API.") from exc
    if not isinstance(parsed, dict):
        raise PolyHavenError("Unexpected response structure from Poly Haven API.")
    return parsed


def fetch_hdri_offer(
    raw_input: str,
    resolution: str = "1k",
    *,
    timeout: float = 15.0,
) -> PolyHavenHdriOffer:
    """Synchronously query Poly Haven metadata & exact file size/MD5 for an HDRI asset."""
    asset_id = parse_polyhaven_asset_id(raw_input)
    res = str(resolution or "1k").strip().lower()
    if res not in SUPPORTED_HDRI_RESOLUTIONS:
        raise PolyHavenError(f"Unsupported HDRI resolution '{resolution}'. Choose one of {SUPPORTED_HDRI_RESOLUTIONS}.")

    info = _get_json(f"{POLYHAVEN_API_BASE}/info/{asset_id}", timeout=timeout)
    asset_type = info.get("type")
    if asset_type != 0:
        raise PolyHavenError(f"Poly Haven asset '{asset_id}' is not an HDRI environment (type={asset_type}).")
    name = str(info.get("name") or asset_id.replace("_", " ").title()).strip()

    files = _get_json(f"{POLYHAVEN_API_BASE}/files/{asset_id}", timeout=timeout)
    hdri_map = files.get("hdri")
    if not isinstance(hdri_map, dict):
        raise PolyHavenError(f"No HDRI downloads listed for '{asset_id}'.")
    res_map = hdri_map.get(res)
    if not isinstance(res_map, dict) or not isinstance(res_map.get("hdr"), dict):
        available = ", ".join(sorted(k for k in hdri_map if isinstance(k, str))) or "none"
        raise PolyHavenError(f"Resolution '{res.upper()}' (.hdr) is unavailable for '{asset_id}' (available: {available}).")

    hdr_entry = res_map["hdr"]
    dl_url = str(hdr_entry.get("url") or "").strip()
    if not dl_url.startswith(POLYHAVEN_DL_PREFIX):
        raise PolyHavenError(f"Unexpected download host in Poly Haven response: {dl_url!r}")

    try:
        size_bytes = int(hdr_entry.get("size") or 0)
    except (TypeError, ValueError) as exc:
        raise PolyHavenError("Invalid file size reported by Poly Haven API.") from exc
    if size_bytes <= 0 or size_bytes > MAX_HDRI_DOWNLOAD_BYTES:
        raise PolyHavenError(f"Refusing unexpected HDRI file size ({size_bytes} bytes).")

    md5 = str(hdr_entry.get("md5") or "").strip().lower()
    if not _MD5_RE.match(md5):
        raise PolyHavenError("Invalid MD5 checksum reported by Poly Haven API.")

    url_name = PurePosixPath(urlparse(dl_url).path).name
    filename = url_name if url_name.endswith(".hdr") and "/" not in url_name else f"{asset_id}_{res}.hdr"
    choice_slug = _choice_slug_for(asset_id, res)

    log.info(
        "Resolved Poly Haven HDRI offer: id=%s res=%s size=%d md5=%s",
        asset_id,
        res,
        size_bytes,
        md5,
    )
    return PolyHavenHdriOffer(
        asset_id=asset_id,
        choice_slug=choice_slug,
        name=name,
        resolution=res,
        filename=filename,
        url=dl_url,
        size_bytes=size_bytes,
        md5=md5,
    )


def _record_manifest_entry(offer: PolyHavenHdriOffer, hdr_dir: Path) -> None:
    if offer.choice_slug in RELIGHT_HDR_CHOICES:
        return
    manifest_path = hdr_dir / POLYHAVEN_HDR_MANIFEST
    manifest: dict[str, dict] = {}
    if manifest_path.is_file():
        try:
            loaded = json.loads(manifest_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                manifest = loaded
        except (OSError, ValueError, TypeError):
            manifest = {}

    manifest[offer.choice_slug] = {
        "label": offer.display_label,
        "filename": offer.filename,
        "asset_id": offer.asset_id,
        "resolution": offer.resolution,
        "size": offer.size_bytes,
        "md5": offer.md5,
        "license": "CC0-1.0",
        "source": f"https://polyhaven.com/a/{offer.asset_id}",
    }
    hdr_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=hdr_dir) as staging:
        staged = Path(staging) / POLYHAVEN_HDR_MANIFEST
        staged.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        staged.replace(manifest_path)


def is_offer_installed(offer: PolyHavenHdriOffer, hdr_dir: Path) -> bool:
    """Return True if the exact HDRI file is already present and matches size + MD5."""
    target = hdr_dir / offer.filename
    if not target.is_file():
        return False
    try:
        if target.stat().st_size != offer.size_bytes:
            return False
        digest = hashlib.md5(target.read_bytes()).hexdigest().lower()
    except OSError:
        return False
    if digest != offer.md5:
        return False
    _record_manifest_entry(offer, hdr_dir)
    return True


def download_hdri(
    offer: PolyHavenHdriOffer,
    hdr_dir: Path,
    *,
    timeout: float = 60.0,
) -> Path:
    """Synchronously download, MD5-verify, and atomically store a Poly Haven HDRI."""
    target = hdr_dir / offer.filename
    if is_offer_installed(offer, hdr_dir):
        log.info("Poly Haven HDRI already installed and verified: %s", target)
        return target

    req = Request(offer.url, headers={"User-Agent": POLYHAVEN_USER_AGENT})
    data = bytearray()
    hasher = hashlib.md5()
    limit = offer.size_bytes
    try:
        with urlopen(req, timeout=timeout) as response:
            while len(data) <= limit:
                chunk = response.read(min(128 * 1024, limit + 1 - len(data)))
                if not chunk:
                    break
                data.extend(chunk)
                hasher.update(chunk)
    except HTTPError as exc:
        raise PolyHavenError(f"Download failed with HTTP {exc.code}.") from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise PolyHavenError(f"Download failed: {exc}") from exc

    if len(data) != offer.size_bytes:
        raise PolyHavenError(
            f"Downloaded size mismatch for {offer.filename}: expected {offer.size_bytes} bytes, got {len(data)} bytes."
        )
    digest = hasher.hexdigest().lower()
    if digest != offer.md5:
        raise PolyHavenError(
            f"MD5 checksum mismatch for {offer.filename}: expected {offer.md5}, got {digest}."
        )

    hdr_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=hdr_dir) as staging:
        staged = Path(staging) / offer.filename
        staged.write_bytes(data)
        staged.replace(target)

    _record_manifest_entry(offer, hdr_dir)
    log.info("Downloaded and verified Poly Haven CC0 HDRI: %s (%d bytes)", target, offer.size_bytes)
    return target
