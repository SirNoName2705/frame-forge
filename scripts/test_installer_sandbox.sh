#!/usr/bin/env bash
set -euo pipefail

usage() {
    cat <<'USAGE'
Usage: scripts/test_installer_sandbox.sh [installer|app|start-installed|clean] [args...]
  installer       Run install.sh with sandbox defaults.
  app             Run the current checkout with sandbox app data and logs.
  start-installed Launch the sandbox Desktop starter, or Docker if Desktop is absent.
  clean           Remove the sandbox directory.
Set FRAME_FORGE_SANDBOX_DIR to override /tmp/frame-forge-sandbox.
USAGE
}

die() {
    printf 'Error: %s\n' "$*" >&2
    exit 1
}

case ${1:-} in
    ''|--help|-h) usage; exit 0 ;;
    installer|app|start-installed|clean) action=$1; shift ;;
    *) usage >&2; die "Unknown command: $1" ;;
esac

REPO_ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
SANDBOX=$(realpath -m -- "${FRAME_FORGE_SANDBOX_DIR:-/tmp/frame-forge-sandbox}")
home_dir=$(realpath -m -- "$HOME")
if [[ $SANDBOX == / || $SANDBOX == /tmp ||
      $home_dir == "$SANDBOX" || $home_dir == "$SANDBOX/"* ||
      $REPO_ROOT == "$SANDBOX" || $REPO_ROOT == "$SANDBOX/"* ||
      ( -z ${FRAME_FORGE_SANDBOX_DIR:-} && $SANDBOX != /tmp/* ) ]]; then
    die "Unsafe sandbox directory: $SANDBOX"
fi

export XDG_DATA_HOME="$SANDBOX/share"
export XDG_CONFIG_HOME="$SANDBOX/config"
export UV_LINK_MODE=copy

case $action in
    installer)
        mkdir -p -- "$SANDBOX"
        cd -- "$SANDBOX"
        exec bash "$REPO_ROOT/install.sh" "$@"
        ;;
    app)
        cd -- "$REPO_ROOT"
        export FRAME_FORGE_LOCAL_DIR="$SANDBOX/app-local"
        export FRAME_FORGE_LOGS_DIR="$FRAME_FORGE_LOCAL_DIR/logs"
        exec uv run frame-forge "$@"
        ;;
    start-installed)
        for starter in "$XDG_CONFIG_HOME/frame-forge/installer"/start-{desktop,docker}; do
            if [[ -x $starter ]]; then
                cd -- "$SANDBOX"
                exec "$starter" "$@"
            fi
        done
        die "No installed starter in $SANDBOX. Run the installer command first."
        ;;
    clean)
        [[ $# == 0 ]] || die "clean takes no arguments."
        rm -rf -- "$SANDBOX"
        ;;
esac
