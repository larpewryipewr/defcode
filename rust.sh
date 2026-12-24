#!/bin/sh
# Build and install Helium Code Full Rust Terminal UI on Linux.
set -eu

REPO="https://github.com/larpewryipewr/defcode.git"
INSTALL_HOME="${DEFCODE_HOME:-${XDG_DATA_HOME:-$HOME/.local/share}/defcode}"
BIN_DIR="${DEFCODE_BIN_DIR:-$HOME/.local/bin}"
TEMP_DIR="$(mktemp -d "${TMPDIR:-/tmp}/defcode-rust.XXXXXX")"
cleanup() { rm -rf "$TEMP_DIR"; }
trap cleanup EXIT HUP INT TERM

if ! command -v cargo >/dev/null 2>&1; then
    printf '%s\n' "Rust/Cargo was not found. Install Rust from https://www.rust-lang.org/tools/install and retry."
    exit 1
fi

if [ -f "$(dirname "$0")/rust/Cargo.toml" ]; then
    SOURCE_DIR="$(CDPATH= cd -- "$(dirname "$0")" && pwd)"
else
    if ! command -v git >/dev/null 2>&1; then
        printf '%s\n' "Git is required to download Helium Code source."
        exit 1
    fi
    git clone --depth 1 --branch "${DEFCODE_REF:-main}" "$REPO" "$TEMP_DIR/defcode"
    SOURCE_DIR="$TEMP_DIR/defcode"
fi

if [ -z "${DEFCODE_ENGINE:-}" ] && [ ! -x "$INSTALL_HOME/venv/bin/defcode" ] && ! command -v defcode >/dev/null 2>&1; then
    printf '%s\n' "Helium Code Python engine not detected; installing the engine first..."
    sh "$SOURCE_DIR/install.sh"
fi

mkdir -p "$BIN_DIR" "$INSTALL_HOME/rust"
cargo build --manifest-path "$SOURCE_DIR/rust/Cargo.toml" --release --locked --target-dir "$TEMP_DIR/target"

install -m 755 "$TEMP_DIR/target/release/defcode-rs" "$INSTALL_HOME/rust/defcode-rs"
if [ -n "${DEFCODE_ENGINE:-}" ]; then
    ENGINE="$DEFCODE_ENGINE"
elif [ -x "$INSTALL_HOME/venv/bin/defcode" ]; then
    ENGINE="$INSTALL_HOME/venv/bin/defcode"
elif command -v defcode >/dev/null 2>&1; then
    ENGINE="$(command -v defcode)"
else
    printf '%s\n' "Helium Code Python engine was not found. Run install.sh first."
    exit 1
fi
cat > "$BIN_DIR/defcode-rs" <<EOF
#!/bin/sh
DEFCODE_ENGINE="\${DEFCODE_ENGINE:-$ENGINE}"
export DEFCODE_ENGINE
exec "$INSTALL_HOME/rust/defcode-rs" "\$@"
EOF
chmod 755 "$BIN_DIR/defcode-rs"

printf '\nHelium Code Full installed: %s\n' "$BIN_DIR/defcode-rs"
printf '%s\n' "For a Free AI invitation, run: defcode-rs free access"
case ":$PATH:" in
    *":$BIN_DIR:"*) ;;
    *) printf 'Add %s to PATH before running defcode-rs.\n' "$BIN_DIR" ;;
esac
