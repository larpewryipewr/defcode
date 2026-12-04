#!/bin/sh
# Remove DefCode Lite, Rust Full, GUI and desktop pet. Config is preserved unless --purge.
set -eu
PURGE=0
[ "${1:-}" = "--purge" ] && PURGE=1
printf '%s\n' "This removes DefCode applications, virtual environments, launchers and desktop shortcuts."
if [ "$PURGE" -eq 1 ]; then printf '%s\n' "WARNING: --purge also removes provider settings and installed plugins."; fi
printf 'Continue? [y/N] '
read answer || true
case "$answer" in y|Y|yes|YES) ;; *) echo "Cancelled."; exit 0;; esac
HOME_DIR="${HOME:-}"
[ -n "$HOME_DIR" ] || { echo "HOME is not set."; exit 1; }
DATA_HOME="${XDG_DATA_HOME:-$HOME_DIR/.local/share}"
CONFIG_HOME="${XDG_CONFIG_HOME:-$HOME_DIR/.config}"
BIN_DIR="$HOME_DIR/.local/bin"
case "${DEFCODE_HOME:-}" in
  "" ) ;;
  "$HOME_DIR"|"/") echo "Refusing unsafe DEFCODE_HOME path."; exit 1;;
  * ) rm -rf -- "$DEFCODE_HOME";;
esac
rm -rf -- "$DATA_HOME/defcode"
rm -f -- "$BIN_DIR/defcode" "$BIN_DIR/defcode-rs" "$BIN_DIR/defcode-desktop" "$BIN_DIR/defcode-pet"
rm -f -- "$HOME_DIR/.local/share/applications/defcode.desktop" "$HOME_DIR/.local/share/applications/defcode-pet.desktop"
rm -f -- "$HOME_DIR/.local/share/icons/hicolor/scalable/apps/defcode.svg"
if [ "$PURGE" -eq 1 ]; then
  rm -rf -- "$CONFIG_HOME/defcode" "$DATA_HOME/defcode-rust"
fi
if command -v update-desktop-database >/dev/null 2>&1; then update-desktop-database "$HOME_DIR/.local/share/applications" >/dev/null 2>&1 || true; fi
echo "DefCode applications removed."
if [ "$PURGE" -eq 0 ]; then echo "Configuration and installed Python/Rust plugins were preserved. Run with --purge to remove them too."; fi
