#!/bin/sh
# Remove Helium Code Lite, Rust Full, GUI and desktop pet. Config is preserved unless --purge.
set -eu
PURGE=0
case "${1:-}" in
  "") ;;
  --purge) PURGE=1 ;;
  *) printf 'Usage: %s [--purge]\n' "$0" >&2; exit 2 ;;
esac
printf '%s\n' "This removes Helium Code applications, virtual environments, launchers and desktop shortcuts."
if [ "$PURGE" -eq 1 ]; then printf '%s\n' "WARNING: --purge also removes provider settings and installed plugins."; fi
printf 'Continue? [y/N] '
read answer || true
case "$answer" in y|Y|yes|YES) ;; *) echo "Cancelled."; exit 0;; esac
HOME_DIR="${HOME:-}"
[ -n "$HOME_DIR" ] || { echo "HOME is not set."; exit 1; }
DATA_HOME="${XDG_DATA_HOME:-$HOME_DIR/.local/share}"
CONFIG_HOME="${XDG_CONFIG_HOME:-$HOME_DIR/.config}"
BIN_DIR="${DEFCODE_BIN_DIR:-$HOME_DIR/.local/bin}"
INSTALL_DIR="${DEFCODE_HOME:-$DATA_HOME/defcode}"
rm -rf -- "$INSTALL_DIR/venv" "$INSTALL_DIR/rust"
if [ "$(readlink "$BIN_DIR/helium" 2>/dev/null || true)" = defcode ]; then rm -f -- "$BIN_DIR/helium"; fi
rm -f -- "$DATA_HOME/icons/hicolor/256x256/apps/helium-code.png"
rm -f -- "$BIN_DIR/defcode" "$BIN_DIR/defcode-rs" "$BIN_DIR/defcode-desktop" "$BIN_DIR/defcode-pet"
rm -f -- "$DATA_HOME/applications/defcode.desktop" "$DATA_HOME/applications/defcode-pet.desktop"
rm -f -- "$DATA_HOME/icons/hicolor/scalable/apps/defcode.svg"
if [ "$PURGE" -eq 1 ]; then
  if [ "$(uname -s)" = Darwin ]; then
    rm -rf -- "$HOME_DIR/Library/Application Support/Helium Code"
  else
    rm -rf -- "$CONFIG_HOME/defcode"
  fi
  rm -rf -- "$DATA_HOME/defcode-rust"
fi
if command -v update-desktop-database >/dev/null 2>&1; then update-desktop-database "$DATA_HOME/applications" >/dev/null 2>&1 || true; fi
echo "Helium Code applications removed."
if [ "$PURGE" -eq 0 ]; then echo "Configuration and installed Python/Rust plugins were preserved. Run with --purge to remove them too."; fi
