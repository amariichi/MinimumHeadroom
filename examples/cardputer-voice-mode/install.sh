#!/usr/bin/env bash
# Run from any directory on the Linux PC that hosts Minimum Headroom.
set -eu
exec python3 "$(dirname -- "$0")/install.py" "$@"
