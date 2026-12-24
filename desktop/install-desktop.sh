#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
BIN_DIR="${DEFCODE_BIN_DIR:-$HOME/.local/bin}"
DATA_DIR="${XDG_DATA_HOME:-$HOME/.local/share}"
DESKTOP_DIR="$DATA_DIR/applications"
ICON_DIR="$DATA_DIR/icons/hicolor/256x256/apps"
TARGET_DIR="${CARGO_TARGET_DIR:-$ROOT/desktop/target}"

command -v cargo >/dev/null 2>&1 || { echo "Rust/Cargo is required."; exit 1; }
command -v python3 >/dev/null 2>&1 || { echo "Python 3 is required. Install the Helium Code engine first."; exit 1; }

echo "[Helium Code] Building native desktop app..."
cargo build --locked --release --manifest-path "$ROOT/desktop/Cargo.toml" --target-dir "$TARGET_DIR" --bins

mkdir -p "$BIN_DIR" "$DESKTOP_DIR" "$ICON_DIR"
install -m 755 "$TARGET_DIR/release/defcode-desktop" "$BIN_DIR/defcode-desktop"
if [ -x "$TARGET_DIR/release/defcode-pet" ]; then
  install -m 755 "$TARGET_DIR/release/defcode-pet" "$BIN_DIR/defcode-pet"
fi

if [[ "$(uname -s)" == Linux ]]; then
cat > "$DESKTOP_DIR/defcode.desktop" <<EOF
[Desktop Entry]
Version=1.0
Type=Application
Name=Helium Code
GenericName=AI Coding Assistant
Comment=Helium Code AI desktop workspace
Exec="$BIN_DIR/defcode-desktop"
Icon=helium-code
Terminal=false
Categories=Development;Utility;
StartupNotify=true
EOF

cat > "$DESKTOP_DIR/defcode-pet.desktop" <<EOF
[Desktop Entry]
Version=1.0
Type=Application
Name=Helium Code Pet
Comment=Animated AI desktop companion
Exec="$BIN_DIR/defcode-pet"
Icon=helium-code
Terminal=false
Categories=Utility;
StartupNotify=true
EOF

install -m 644 "$ROOT/assets/defcode-icon-256.png" "$ICON_DIR/helium-code.png"

chmod 644 "$DESKTOP_DIR/defcode.desktop" "$DESKTOP_DIR/defcode-pet.desktop" "$ICON_DIR/helium-code.png"
if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "$DESKTOP_DIR" >/dev/null 2>&1 || true
fi

echo "App menu: search for Helium Code"
fi
echo
echo "Helium Code Desktop installed."
echo "Free AI invitations: https://def-code-join.base44.app/"
echo "Command: $BIN_DIR/defcode-desktop"
echo "Pet: $BIN_DIR/defcode-pet"
case ":$PATH:" in *":$BIN_DIR:"*) ;; *) echo "Add ~/.local/bin to PATH if you want to launch it by command." ;; esac
