#!/bin/sh
# Helium Code installer for Linux, macOS, FreeBSD and other Unix-like systems.
set -eu

SOURCE_REF="${DEFCODE_REF:-main}"
case "$SOURCE_REF" in *[!a-zA-Z0-9._/-]*) echo "Invalid DEFCODE_REF" >&2; exit 1 ;; esac
REPO_ARCHIVE="https://github.com/larpewryipewr/defcode/archive/${SOURCE_REF}.tar.gz"
DATA_HOME="$HOME/.local/share"
if [ -n "${XDG_DATA_HOME:-}" ]; then DATA_HOME="$XDG_DATA_HOME"; fi
INSTALL_DIR="$DATA_HOME/defcode"
if [ -n "${DEFCODE_HOME:-}" ]; then INSTALL_DIR="$DEFCODE_HOME"; fi
VENV_DIR="$INSTALL_DIR/venv"
BIN_DIR="$HOME/.local/bin"
if [ -n "${DEFCODE_BIN_DIR:-}" ]; then BIN_DIR="$DEFCODE_BIN_DIR"; fi
LAUNCHER="$BIN_DIR/defcode"

say() { printf '%s\n' "$*"; }
die() { say "Helium Code installer: ERROR: $*" >&2; exit 1; }

find_python() {
    for candidate in python3 python; do
        if command -v "$candidate" >/dev/null 2>&1; then
            version=$("$candidate" -c 'import sys; print("%d.%d" % sys.version_info[:2])' 2>/dev/null || true)
            major=$(printf '%s' "$version" | cut -d. -f1)
            minor=$(printf '%s' "$version" | cut -d. -f2)
            if [ "$major" = "3" ] && [ -n "$minor" ] && [ "$minor" -ge 11 ] 2>/dev/null; then
                printf '%s\n' "$candidate"
                return 0
            fi
        fi
    done
    return 1
}

PYTHON="$(find_python)" || die "Python 3.11 or newer is required. Install Python and run this installer again."

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" 2>/dev/null && pwd || true)
TEMP_DIR=""
cleanup() {
    if [ -n "$TEMP_DIR" ] && [ -d "$TEMP_DIR" ]; then
        rm -rf "$TEMP_DIR"
    fi
}
trap cleanup EXIT HUP INT TERM

if [ -n "$SCRIPT_DIR" ] && [ -f "$SCRIPT_DIR/pyproject.toml" ]; then
    SOURCE_DIR="$SCRIPT_DIR"
    say "Using local Helium Code source: $SOURCE_DIR"
else
    command -v tar >/dev/null 2>&1 || die "The tar command is required."
    TEMP_DIR=$(mktemp -d "${TMPDIR:-/tmp}/defcode-install.XXXXXX") || die "Could not create a temporary directory."
    ARCHIVE="$TEMP_DIR/defcode.tar.gz"
    if command -v curl >/dev/null 2>&1; then
        curl -fL --retry 2 "$REPO_ARCHIVE" -o "$ARCHIVE" || die "Could not download Helium Code from GitHub."
    elif command -v fetch >/dev/null 2>&1; then
        fetch -o "$ARCHIVE" "$REPO_ARCHIVE" || die "Could not download Helium Code from GitHub."
    else
        die "Install curl or fetch, or run install.sh from a Helium Code source checkout."
    fi
    mkdir "$TEMP_DIR/source"
    tar -xzf "$ARCHIVE" -C "$TEMP_DIR/source" --strip-components=1 || die "Could not extract the Helium Code archive."
    SOURCE_DIR="$TEMP_DIR/source"
fi

[ -f "$SOURCE_DIR/pyproject.toml" ] || die "The source directory does not contain pyproject.toml."

mkdir -p "$INSTALL_DIR" "$BIN_DIR"
if [ ! -x "$VENV_DIR/bin/python" ]; then
    "$PYTHON" -m venv "$VENV_DIR" || die "Could not create the Python virtual environment."
fi
"$VENV_DIR/bin/python" -m pip install --upgrade pip || die "Could not upgrade pip."
"$VENV_DIR/bin/python" -m pip install "$SOURCE_DIR" || die "Could not install Helium Code."

cat > "$LAUNCHER" <<EOF
#!/bin/sh
exec "$VENV_DIR/bin/defcode" "\$@"
EOF
chmod 755 "$LAUNCHER"
if [ ! -e "$BIN_DIR/helium" ] || cmp -s "$BIN_DIR/helium" "$LAUNCHER"; then
    ln -sf defcode "$BIN_DIR/helium"
else
    say "Existing helium launcher preserved. Use defcode."
fi

say ""
say "Engine version:"
"$VENV_DIR/bin/defcode" --version || true
say "Launcher: $LAUNCHER"
case ":$PATH:" in
    *":$BIN_DIR:"*) ;;
    *) say "Add this directory to PATH to use 'defcode' everywhere:"
       say "  export PATH=\"$BIN_DIR:\$PATH\"" ;;
esac
say ""
LANG_TAG="${LC_ALL:-${LC_MESSAGES:-${LANG:-en}}}"
case "$LANG_TAG" in
  ru*) DONE="Helium Code Lite 0.3.0.1 успешно установлен."; NEXT="Следующие шаги:"; VIDEO="Для обработки видео отдельно установи FFmpeg."; RUST="Helium Code Full Rust CLI: ./rust.sh (нужны Git, Rust/Cargo и Helium Code Lite engine).; Desktop GUI + Pet: ./rustapp.sh (нужен Rust/Cargo)." ;;
  nl*) DONE="Helium Code Lite 0.3.0.1 is succesvol geïnstalleerd."; NEXT="Volgende stappen:"; VIDEO="Installeer FFmpeg apart voor videoverwerking."; RUST="Helium Code Full Rust CLI: ./rust.sh (Git, Rust/Cargo en Helium Code Lite engine vereist).; Desktop GUI + Pet: ./rustapp.sh (Rust/Cargo vereist)." ;;
  de*) DONE="Helium Code Lite 0.3.0.1 wurde erfolgreich installiert."; NEXT="Nächste Schritte:"; VIDEO="Installiere FFmpeg separat für die Videoverarbeitung."; RUST="Helium Code Full Rust CLI: ./rust.sh (Git, Rust/Cargo und Helium Code Lite engine erforderlich).; Desktop GUI + Pet: ./rustapp.sh (Rust/Cargo erforderlich)." ;;
  es*) DONE="Helium Code Lite 0.3.0.1 se instaló correctamente."; NEXT="Siguientes pasos:"; VIDEO="Instala FFmpeg por separado para procesar vídeos."; RUST="Helium Code Full Rust CLI: ./rust.sh (requiere Git, Rust/Cargo y Helium Code Lite engine).; Desktop GUI + Pet: ./rustapp.sh (requiere Rust/Cargo)." ;;
  fr*) DONE="Helium Code Lite 0.3.0.1 installé avec succès."; NEXT="Étapes suivantes :"; VIDEO="Installez FFmpeg séparément pour traiter les vidéos."; RUST="Helium Code Full Rust CLI : ./rust.sh (Git, Rust/Cargo et Helium Code Lite engine requis).\n  Desktop GUI + Pet : ./rustapp.sh (Rust/Cargo requis)." ;;
  *) DONE="Helium Code Lite 0.3.0.1 installed successfully."; NEXT="Next steps:"; VIDEO="Install FFmpeg separately for video attachments."; RUST="Helium Code Full Rust CLI: run ./rust.sh (Git, Rust/Cargo and Helium Code Lite engine required).; Desktop GUI + Pet: run ./rustapp.sh (Rust/Cargo required)." ;;
esac
say "$DONE"
say "$NEXT"
say "  helium setup"
say "  defcode doctor"
say "  defcode free access"
say ""
say "$VIDEO"
say "$RUST"
say "Run 'defcode --help' to see available commands."
