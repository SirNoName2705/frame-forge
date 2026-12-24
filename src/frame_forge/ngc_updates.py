"""Manual NGC registry version discovery ('Check for Updates') for native Maxine SDKs."""

from __future__ import annotations

import base64
import json
import os
import re
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.request
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from frame_forge.config import AppPaths
from frame_forge.logger import get_logger
from frame_forge.models_catalog import SDK_CORES
from frame_forge.ngc_credentials import build_ngc_child_env
from frame_forge.ngc_output import safe_ngc_output
from frame_forge.sdk_lifecycle import (
    SDK_FAMILIES,
    active_sdk_version,
    list_installed_sdk_versions,
    normalize_sdk_version,
    version_sort_key,
)

log = get_logger("ngc_updates")

NGC_AUTH_URL = (
    "https://authn.nvidia.com/token?service=ngc&scope=group/ngc:nvidia&group/ngc:nvidia/maxine"
)
NGC_ORG = "nvidia"
NGC_TEAM = "maxine"

_EXCLUDED_PLATFORM_RE = re.compile(
    r"(?:^|[_.\-])(win|windows|aarch64|arm64|tegra|jetson|macos|darwin)(?:$|[_.\-])",
    re.IGNORECASE,
)
_NUMERIC_VERSION_RE = re.compile(r"^\d+(?:\.\d+)+$")

# Canonical NGC resource names per Maxine family
NGC_CORE_RESOURCES: dict[str, str] = {
    "vfx": "vfx_sdk_core",
    "ar": "ar_sdk_core",
    "afx": "maxine_linux_audio_effects_sdk",
}


class NgcUpdateCheckError(RuntimeError):
    """User-facing error raised when an explicit NGC update check fails."""

    def __init__(self, message: str, *, auth_failed: bool = False) -> None:
        super().__init__(message)
        self.auth_failed = auth_failed


@dataclass(frozen=True, slots=True)
class NgcSdkRelease:
    """Metadata for one Linux x86_64 Maxine SDK release available on NGC."""

    family: str
    version: str
    raw_version_tag: str
    ngc_target: str
    created_date: str | None
    size_bytes: int | None
    is_curated: bool
    curation_note: str


@dataclass(frozen=True, slots=True)
class SdkFamilyUpdateReport:
    """Combined local + remote version report for one Maxine SDK family."""

    family: str
    title: str
    active_version: str | None
    installed_versions: tuple[str, ...]
    tested_up_to: str
    available_releases: tuple[NgcSdkRelease, ...]

    @property
    def latest_release(self) -> NgcSdkRelease | None:
        return self.available_releases[0] if self.available_releases else None

    @property
    def latest_curated_release(self) -> NgcSdkRelease | None:
        for rel in self.available_releases:
            if rel.is_curated:
                return rel
        return None

    @property
    def newer_releases(self) -> tuple[NgcSdkRelease, ...]:
        if not self.active_version:
            return self.available_releases
        active_key = version_sort_key(self.active_version)
        return tuple(
            rel for rel in self.available_releases if version_sort_key(rel.version) > active_key
        )

    @property
    def recommended_upgrade(self) -> NgcSdkRelease | None:
        """Prefer the newest curated update over active; otherwise the newest NGC update."""
        newer = self.newer_releases
        if not newer:
            return None
        for rel in newer:
            if rel.is_curated:
                return rel
        return newer[0]


def is_linux_x86_64_version_tag(family: str, raw_tag: str) -> bool:
    """Filter raw NGC version tags to Linux x86_64 releases only."""
    tag = raw_tag.strip()
    if not tag or _EXCLUDED_PLATFORM_RE.search(tag):
        return False
    if family in ("vfx", "ar"):
        if "linux" not in tag.lower():
            return False
        norm = normalize_sdk_version(tag)
        return bool(_NUMERIC_VERSION_RE.fullmatch(norm))
    if family == "afx":
        norm = normalize_sdk_version(tag)
        return bool(_NUMERIC_VERSION_RE.fullmatch(norm))
    return False


def _obtain_bearer_token(api_key: str, *, timeout: float = 10.0) -> str:
    """Exchange an NGC API key for a Bearer token (personal `nvapi-` keys are Bearer tokens)."""
    if api_key.startswith("nvapi-"):
        return api_key
    basic = base64.b64encode(f"$oauthtoken:{api_key}".encode()).decode("ascii")
    req = urllib.request.Request(
        NGC_AUTH_URL,
        headers={
            "Authorization": f"Basic {basic}",
            "Accept": "application/json",
            "User-Agent": "FrameForge-SDK-Check/1.0",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            raise NgcUpdateCheckError(
                f"NGC authentication failed (HTTP {exc.code}). Verify your NGC API key in Settings.",
                auth_failed=True,
            ) from None
        raise NgcUpdateCheckError(
            f"NGC authentication service returned HTTP {exc.code}."
        ) from None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        reason = getattr(exc, "reason", exc)
        raise NgcUpdateCheckError(
            f"Could not reach NVIDIA NGC ({reason}). Offline rollback between local SDK versions remains available."
        ) from None
    except json.JSONDecodeError:
        raise NgcUpdateCheckError("Received an invalid authentication response from NGC.") from None

    token = payload.get("token") if isinstance(payload, dict) else None
    if not isinstance(token, str) or not token:
        raise NgcUpdateCheckError(
            "NGC did not return an access token. Check your NGC key permissions.",
            auth_failed=True,
        )
    return token


def _extract_version_records(data: object) -> list[dict[str, object]]:
    """Extract version dicts from either NGC REST v2 payloads or `ngc registry resource list` JSON."""
    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict)]
    if not isinstance(data, dict):
        return []
    for key in ("recipeVersions", "resourceVersions", "versions", "results", "resources"):
        items = data.get(key)
        if isinstance(items, list):
            return [item for item in items if isinstance(item, dict)]
    # Single version object fallback
    if "versionId" in data or "version" in data:
        return [data]
    return []


def _query_resource_versions_http(
    resource_name: str,
    bearer_token: str | None,
    *,
    timeout: float = 12.0,
) -> list[dict[str, object]]:
    """Query NGC REST v2 endpoints for all versions of `nvidia/maxine/<resource_name>`."""
    urls = (
        f"https://api.ngc.nvidia.com/v2/org/{NGC_ORG}/team/{NGC_TEAM}/resources/{resource_name}/versions?page-size=100",
        f"https://api.ngc.nvidia.com/v2/resources/{NGC_ORG}/{NGC_TEAM}/{resource_name}/versions?page-size=100",
    )
    last_error: NgcUpdateCheckError | None = None
    for url in urls:
        headers = {
            "Accept": "application/json",
            "User-Agent": "FrameForge-SDK-Check/1.0",
        }
        if bearer_token:
            headers["Authorization"] = f"Bearer {bearer_token}"
        req = urllib.request.Request(url, headers=headers, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                parsed = json.loads(raw)
                records = _extract_version_records(parsed)
                if records:
                    return records
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403):
                last_error = NgcUpdateCheckError(
                    f"NGC denied access to {resource_name} (HTTP {exc.code}). Check your NGC API key.",
                    auth_failed=True,
                )
                continue
            if exc.code == 404:
                last_error = NgcUpdateCheckError(
                    f"NGC resource nvidia/maxine/{resource_name} was not found (HTTP 404)."
                )
                continue
            last_error = NgcUpdateCheckError(
                f"NGC query for {resource_name} failed (HTTP {exc.code})."
            )
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            reason = getattr(exc, "reason", exc)
            raise NgcUpdateCheckError(
                f"Network error while contacting NGC ({reason}). Offline rollback remains available."
            ) from None
        except json.JSONDecodeError:
            last_error = NgcUpdateCheckError(f"Invalid JSON returned by NGC for {resource_name}.")

    if last_error is not None:
        raise last_error
    return []


def _find_ngc_binary() -> str | None:
    binary = shutil.which("ngc")
    if binary:
        return binary
    local_bin = Path.home() / ".local/bin/ngc"
    return str(local_bin) if os.access(local_bin, os.X_OK) else None


def _query_resource_versions_cli(
    resource_name: str,
    api_key: str,
    all_keys: Sequence[str],
    *,
    timeout: float = 20.0,
) -> list[dict[str, object]]:
    """Fallback lookup using `ngc registry resource list` in an isolated temporary NGC_CLI_HOME."""
    binary = _find_ngc_binary()
    if not binary:
        return []
    with tempfile.TemporaryDirectory(prefix="ff-ngc-check-") as tmp:
        env = build_ngc_child_env(api_key)
        env["NGC_CLI_HOME"] = str(Path(tmp) / "ngc-home")
        env["TERM"] = "dumb"
        cmd = [
            binary,
            "registry",
            "resource",
            "list",
            f"{NGC_ORG}/{NGC_TEAM}/{resource_name}:*",
            "--org",
            NGC_ORG,
            "--format_type",
            "json",
        ]
        try:
            proc = subprocess.run(
                cmd,
                env=env,
                cwd=tmp,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            detail = safe_ngc_output(str(exc), all_keys)
            raise NgcUpdateCheckError(f"NGC CLI lookup failed: {detail}") from None

        stdout = proc.stdout.strip()
        combined = safe_ngc_output(f"{proc.stdout}\n{proc.stderr}", all_keys)
        if proc.returncode != 0:
            auth_err = bool(
                re.search(
                    r"\b(401|403|unauthorized|forbidden)\b|authenticat\w* failed|invalid.*key",
                    combined,
                    re.IGNORECASE,
                )
            )
            raise NgcUpdateCheckError(
                "NGC authentication failed. Check your NGC API key in Settings."
                if auth_err
                else f"NGC CLI version query failed for {resource_name}.",
                auth_failed=auth_err,
            )
        if not stdout:
            return []
        try:
            return _extract_version_records(json.loads(stdout))
        except json.JSONDecodeError:
            return []


def build_releases_from_records(
    family: str,
    records: Sequence[dict[str, object]],
) -> tuple[NgcSdkRelease, ...]:
    """Normalize, filter (Linux x86_64), and annotate NGC version records for `family`."""
    spec = SDK_CORES[family]
    resource_name = NGC_CORE_RESOURCES[family]
    tested_up_to = spec.tested_up_to or spec.version
    tested_key = version_sort_key(tested_up_to)

    by_version: dict[str, NgcSdkRelease] = {}
    for rec in records:
        raw_tag = rec.get("versionId") or rec.get("version") or rec.get("tag")
        if not isinstance(raw_tag, str) or not is_linux_x86_64_version_tag(family, raw_tag):
            continue
        norm_ver = normalize_sdk_version(raw_tag)
        created_raw = (
            rec.get("createdDate")
            or rec.get("updatedDate")
            or rec.get("latestVersionCreatedDate")
        )
        created = str(created_raw)[:10] if isinstance(created_raw, str) and created_raw else None
        size_raw = rec.get("totalSizeInBytes") or rec.get("sizeInBytes")
        size_bytes = int(size_raw) if isinstance(size_raw, int | float) and size_raw > 0 else None

        is_curated = version_sort_key(norm_ver) <= tested_key
        if is_curated:
            note = f"Verified with Frame Forge (tested up to {tested_up_to})"
        else:
            note = f"Newer NGC release (Frame Forge tested up to {tested_up_to})"

        by_version[norm_ver] = NgcSdkRelease(
            family=family,
            version=norm_ver,
            raw_version_tag=raw_tag.strip(),
            ngc_target=f"{NGC_ORG}/{NGC_TEAM}/{resource_name}:{raw_tag.strip()}",
            created_date=created,
            size_bytes=size_bytes,
            is_curated=is_curated,
            curation_note=note,
        )

    ordered = sorted(
        by_version.values(),
        key=lambda item: version_sort_key(item.version),
        reverse=True,
    )
    return tuple(ordered)


def check_sdk_updates(
    paths: AppPaths,
    ngc_keys: Sequence[str],
    *,
    families: Sequence[str] = SDK_FAMILIES,
    compute_cap: tuple[int, int] | None = None,
    timeout: float = 12.0,
) -> dict[str, SdkFamilyUpdateReport]:
    """Query NGC for available Linux x86_64 Maxine SDK versions across `families`.

    Retries automatically with an alternate key if two candidate NGC keys are configured and the
    primary key fails authentication. Never runs automatically at startup.
    """
    cleaned_keys = tuple(k.strip() for k in ngc_keys if k and k.strip())
    if not cleaned_keys:
        raise NgcUpdateCheckError(
            "No NGC API key configured. Open Settings to configure a free NVIDIA NGC key first.",
            auth_failed=True,
        )

    last_auth_error: NgcUpdateCheckError | None = None
    for idx, candidate_key in enumerate(cleaned_keys):
        try:
            token = _obtain_bearer_token(candidate_key, timeout=timeout)
            reports: dict[str, SdkFamilyUpdateReport] = {}
            for family in families:
                if family not in SDK_CORES:
                    continue
                resource_name = NGC_CORE_RESOURCES[family]
                try:
                    records = _query_resource_versions_http(
                        resource_name, token, timeout=timeout
                    )
                except NgcUpdateCheckError as http_exc:
                    if http_exc.auth_failed:
                        raise
                    log.debug(
                        "HTTP NGC lookup for %s failed (%s); trying NGC CLI fallback",
                        resource_name,
                        safe_ngc_output(str(http_exc), cleaned_keys),
                    )
                    records = _query_resource_versions_cli(
                        resource_name, candidate_key, cleaned_keys, timeout=max(timeout, 15.0)
                    )
                    if not records:
                        raise

                if not records:
                    records = _query_resource_versions_cli(
                        resource_name, candidate_key, cleaned_keys, timeout=max(timeout, 15.0)
                    )

                releases = build_releases_from_records(family, records)
                installed = list_installed_sdk_versions(
                    paths, family, compute_cap, include_sizes=False
                )
                active_ver = active_sdk_version(paths, family)
                spec = SDK_CORES[family]
                reports[family] = SdkFamilyUpdateReport(
                    family=family,
                    title=spec.title,
                    active_version=active_ver,
                    installed_versions=tuple(item.version for item in installed),
                    tested_up_to=spec.tested_up_to or spec.version,
                    available_releases=releases,
                )
            log.info(
                "Completed NGC SDK update check for families=%s",
                ",".join(reports.keys()),
            )
            return reports
        except NgcUpdateCheckError as exc:
            if exc.auth_failed and idx + 1 < len(cleaned_keys):
                log.warning("Primary NGC key failed auth during update check; trying alternate key")
                last_auth_error = exc
                continue
            raise

    if last_auth_error is not None:
        raise last_auth_error
    raise NgcUpdateCheckError("NGC update check failed.")
