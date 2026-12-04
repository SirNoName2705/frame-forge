#!/usr/bin/env bash
# Use the same host camera setup as the standalone installer.
exec bash "$(dirname -- "$0")/../install.sh" --camera-only
