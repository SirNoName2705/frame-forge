#!/usr/bin/env bash
# Provision the selected native SDKs. Keep credentials out of shell tracing.
set +x
set -euo pipefail
script_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
exec python3 "$script_dir/native_install.py" "$@"
