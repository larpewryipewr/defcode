#!/bin/sh
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
chmod +x "$ROOT/desktop/install-desktop.sh"
exec "$ROOT/desktop/install-desktop.sh" "$@"
