#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
EXECUTABLE="$SCRIPT_DIR/Veriform.exe"

if [[ ! -f "$EXECUTABLE" ]]; then
    printf 'Veriform.exe was not found beside this script: %s\n' "$EXECUTABLE" >&2
    printf 'Build or copy Veriform.exe into this folder, then run this launcher again.\n' >&2
    exit 1
fi

exec "$EXECUTABLE" "$@"
