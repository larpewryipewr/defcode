#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
BIN_DIR="${DEFCODE_BIN_DIR:-$HOME/.local/bin}"
DATA_DIR="${XDG_DATA_HOME:-$HOME/.local/share}"
DESKTOP_DIR="$DATA_DIR/applications"
ICON_DIR="$DATA_DIR/icons/hicolor/scalable/apps"
TARGET_DIR="${CARGO_TARGET_DIR:-$ROOT/desktop/target}"

command -v cargo >/dev/null 2>&1 || { echo "Rust/Cargo is required."; exit 1; }
command -v python3 >/dev/null 2>&1 || { echo "Python 3 is required. Install the DefCode engine first."; exit 1; }

echo "[DefCode] Building native desktop app..."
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
Name=DefCode
GenericName=AI Coding Assistant
Comment=DefCode AI desktop workspace
Exec="$BIN_DIR/defcode-desktop"
Icon=defcode
Terminal=false
Categories=Development;Utility;
StartupNotify=true
EOF

cat > "$DESKTOP_DIR/defcode-pet.desktop" <<EOF
[Desktop Entry]
Version=1.0
Type=Application
Name=DefCode Pet
Comment=Animated AI desktop companion
Exec="$BIN_DIR/defcode-pet"
Icon=defcode
Terminal=false
Categories=Utility;
StartupNotify=true
EOF

cat > "$ICON_DIR/defcode.svg" <<'SVG'
<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128" viewBox="0 0 128 128">
 <defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#7c5cff"/><stop offset="1" stop-color="#22c5b5"/></linearGradient></defs>
 <rect x="4" y="4" width="120" height="120" rx="30" fill="#171827"/>
 <path d="M78 30a38 38 0 1 0 0 68l-8-17a19 19 0 1 1 0-34z" fill="url(#g)"/>
 <path d="M78 47h20v34H78z" rx="8" fill="#fff" opacity=".92"/>
</svg>
SVG

chmod 644 "$DESKTOP_DIR/defcode.desktop" "$DESKTOP_DIR/defcode-pet.desktop" "$ICON_DIR/defcode.svg"
if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "$DESKTOP_DIR" >/dev/null 2>&1 || true
fi

echo "App menu: search for DefCode"
fi
echo
echo "DefCode Desktop installed."
echo "Free AI invitations: https://def-code-join.base44.app/"
echo "Command: $BIN_DIR/defcode-desktop"
echo "Pet: $BIN_DIR/defcode-pet"
case ":$PATH:" in *":$BIN_DIR:"*) ;; *) echo "Add ~/.local/bin to PATH if you want to launch it by command." ;; esac
