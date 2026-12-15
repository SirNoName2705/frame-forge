"""Local environment files and migration of the former HDRI library."""

from __future__ import annotations

import errno
import json
import logging
import shutil
import tempfile
from pathlib import Path

ENVIRONMENTS_SUBDIR = "environments"
POLYHAVEN_HDR_MANIFEST = "polyhaven_installed.json"
_BACKGROUND_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".mp4", ".webm"}
log = logging.getLogger("frame_forge.environments")


def environment_asset_path(directory: Path, filename: str, *, hdr: bool) -> Path | None:
    """Resolve a preset filename in the shared media library."""
    suffixes = {".hdr"} if hdr else _BACKGROUND_SUFFIXES
    path = Path(filename)
    if path.name != filename or path.suffix.lower() not in suffixes:
        return None
    return directory / path


def list_environment_files(directory: Path, *, hdr: bool) -> list[Path]:
    """List either HDRIs or 2D background media in the given directory."""
    suffixes = {".hdr"} if hdr else _BACKGROUND_SUFFIXES
    return sorted(
        path for path in directory.glob("*")
        if path.suffix.lower() in suffixes and path.is_file()
    )


def find_hdr_file(directories: tuple[Path, ...], filename: str) -> Path | None:
    """Resolve an exact HDRI filename, preferring the shared library."""
    for directory in directories:
        path = environment_asset_path(directory, filename, hdr=True)
        if path is not None and path.is_file():
            return path
    return None


def read_hdri_manifest(directory: Path) -> dict:
    try:
        manifest = json.loads((directory / POLYHAVEN_HDR_MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return manifest if isinstance(manifest, dict) else {}


def write_hdri_manifest(directory: Path, entries: dict) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=directory) as staging:
        staged = Path(staging) / POLYHAVEN_HDR_MANIFEST
        staged.write_text(json.dumps(entries, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        staged.replace(directory / POLYHAVEN_HDR_MANIFEST)


def hdr_library_dirs(environments_dir: Path, nvidia_dir: Path) -> tuple[Path, ...]:
    """Search the common library first, then any older libraries still present."""
    return environments_dir, nvidia_dir / "hdr", nvidia_dir / "vfxsdk" / "hdr"


def _move_hdr_without_replacing(source: Path, target: Path) -> None:
    try:
        # A hard link publishes a complete file and fails if the name already exists.
        target.hardlink_to(source.resolve())
    except OSError as exc:
        if exc.errno != errno.EXDEV:
            raise
        # The old SDK directory and the media library can be on separate mounts.
        with tempfile.TemporaryDirectory(dir=target.parent) as staging:
            staged = Path(staging) / source.name
            shutil.copy2(source, staged)
            target.hardlink_to(staged)
    source.unlink()


def migrate_legacy_hdris(nvidia_dir: Path, environments_dir: Path) -> None:
    """Move missing HDRIs and retain preset slugs from the old Poly Haven manifest."""
    legacy = nvidia_dir / "hdr"
    if not legacy.is_dir():
        return
    environments_dir.mkdir(parents=True, exist_ok=True)
    for source in list_environment_files(legacy, hdr=True):
        try:
            _move_hdr_without_replacing(source, environments_dir / source.name)
        except (FileExistsError, FileNotFoundError):
            continue
        except OSError as exc:
            log.warning("Could not move HDRI %s to %s: %s", source, environments_dir, exc)

    filenames = {file.name for file in list_environment_files(environments_dir, hdr=True)}
    legacy_entries = {
        slug: entry for slug, entry in read_hdri_manifest(legacy).items()
        if isinstance(entry, dict) and str(entry.get("filename")) in filenames
    }
    if legacy_entries:
        current = read_hdri_manifest(environments_dir)
        merged = legacy_entries | current
        if merged != current:
            try:
                write_hdri_manifest(environments_dir, merged)
            except OSError as exc:
                log.warning("Could not migrate HDRI metadata to %s: %s", environments_dir, exc)
