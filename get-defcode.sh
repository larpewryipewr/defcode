#!/bin/sh
# DefCode release installer for Linux and macOS.
#
#   curl -fsSL https://raw.githubusercontent.com/larpewryipewr/defcode/main/get-defcode.sh | sh -s -- gui
#
# Usage: get-defcode.sh [gui|full|lite] [--appimage] [--version X.Y.Z] [--download-dir DIR]
#   gui   DefCode GUI  (native desktop app)
#   full  DefCode Full (Rust terminal client, command: defcode-rs)
#   lite  DefCode Lite (Python engine, command: defcode)
#
# Linux: installs the .deb (Debian/Ubuntu) or .rpm (Fedora/RHEL/openSUSE) package; on any other
#        distribution, or with --appimage, installs the .AppImage into ~/.local/bin.
# macOS: GUI installs the .pkg; Full/Lite install the binary into /usr/local/bin (or ~/.local/bin).
# Environment: DEFCODE_VERSION, DEFCODE_BIN_DIR (AppImage / macOS binary directory).
set -eu

REPO="larpewryipewr/defcode"
EDITION=""
FORCE_APPIMAGE=0
DOWNLOAD_DIR=""
VERSION="${DEFCODE_VERSION:-}"

say() { printf '%s\n' "$*"; }
die() { printf 'Error: %s\n' "$*" >&2; exit 1; }

while [ $# -gt 0 ]; do
    case "$1" in
        gui|full|lite) EDITION="$1" ;;
        --appimage) FORCE_APPIMAGE=1 ;;
        --version) shift; [ $# -gt 0 ] || die "--version needs a value"; VERSION="$1" ;;
        --download-dir) shift; [ "$#" -gt 0 ] && [ -n "$1" ] || die "--download-dir needs a directory"; DOWNLOAD_DIR="$1" ;;
        -h|--help) say "Usage: get-defcode.sh [gui|full|lite] [--version X.Y.Z] [--appimage] [--download-dir DIR]"; exit 0 ;;
        *) die "unknown argument: $1 (use gui, full or lite)" ;;
    esac
    shift
done

if [ -z "$EDITION" ]; then
    if [ -r /dev/tty ]; then
        say "Which DefCode edition do you want to install?"
        say "  1) GUI   - native desktop app"
        say "  2) Full  - Rust terminal client"
        say "  3) Lite  - Python engine / CLI"
        printf 'Choose 1-3 [3]: ' > /dev/tty
        read -r CHOICE < /dev/tty || CHOICE=""
        case "$CHOICE" in 1) EDITION=gui ;; 2) EDITION=full ;; *) EDITION=lite ;; esac
    else
        EDITION=lite
    fi
fi

command -v curl >/dev/null 2>&1 || die "curl is required"

case "$EDITION" in
    gui)  LABEL=GUI;  TAG_RE='^v[0-9][0-9.]*-gui$';  TAG_SUFFIX="-gui";  CMD=defcode-desktop ;;
    full) LABEL=Full; TAG_RE='^v[0-9][0-9.]*-rust$'; TAG_SUFFIX="-rust"; CMD=defcode-rs ;;
    lite) LABEL=Lite; TAG_RE='^v[0-9][0-9.]*$';      TAG_SUFFIX="";      CMD=defcode ;;
esac

# --- find the release ------------------------------------------------------------------------
if [ -n "$VERSION" ]; then
    VERSION="${VERSION#v}"
else
    # The Atom feed is used instead of the REST API: it is not subject to the anonymous API rate limit.
    VERSION="$(curl -fsSL "https://github.com/$REPO/releases.atom" \
        | grep -o 'releases/tag/[^"]*' | sed 's#.*/##' \
        | grep -E "(^v0\.2\.[0-9]+$|$TAG_RE)" | head -n 1 | sed 's/^v//; s/-gui$//; s/-rust$//')" || true
    [ -n "$VERSION" ] || die "could not find a published DefCode $LABEL release"
fi
case "$VERSION" in *[!0-9.]*|.*|*..*|*.) die "invalid version: $VERSION" ;; esac
case "$VERSION" in 0.2.*) TAG_SUFFIX="";; esac
TAG="v$VERSION$TAG_SUFFIX"
BASE_URL="https://github.com/$REPO/releases/download/$TAG"
say "DefCode $LABEL $VERSION ($TAG)"

TMP="$(mktemp -d "${TMPDIR:-/tmp}/defcode-get.XXXXXX")"
trap 'rm -rf "$TMP"' EXIT HUP INT TERM

fetch() { # $1 = asset name -> $TMP/$1
    say "Downloading $1 ..."
    curl -fL --progress-bar -o "$TMP/$1" "$BASE_URL/$1" || die "download failed: $BASE_URL/$1"
    case "$VERSION" in
      0.2.*)
        curl -fsSL -o "$TMP/SHA256SUMS.txt" "$BASE_URL/SHA256SUMS.txt" || die "could not download SHA256SUMS.txt"
        expected="$(awk -v name="$1" '$2 == name {print $1}' "$TMP/SHA256SUMS.txt")"
        if command -v sha256sum >/dev/null 2>&1; then
          actual="$(sha256sum < "$TMP/$1")"
        elif command -v shasum >/dev/null 2>&1; then
          actual="$(shasum -a 256 < "$TMP/$1")"
        else
          die "sha256sum or shasum is required"
        fi
        [ -n "$expected" ] && [ "$expected" = "${actual%% *}" ] || die "SHA-256 mismatch for $1"
        ;;
    esac
    if [ -n "$DOWNLOAD_DIR" ]; then
        mkdir -p "$DOWNLOAD_DIR"
        install -m 644 "$TMP/$1" "$DOWNLOAD_DIR/$1"
        say "Saved $DOWNLOAD_DIR/$1"
        exit 0
    fi
}

run_root() {
    if [ "$(id -u)" -eq 0 ]; then "$@"
    elif command -v sudo >/dev/null 2>&1; then sudo "$@"
    else die "root privileges are required: re-run as root or install sudo (or use --appimage)"
    fi
}

bin_dir() {
    if [ -n "${DEFCODE_BIN_DIR:-}" ]; then printf '%s' "$DEFCODE_BIN_DIR"; else printf '%s' "$HOME/.local/bin"; fi
}

install_appimage() {
    ASSET="DefCode-$LABEL-$VERSION-x86_64.AppImage"
    fetch "$ASSET"
    DEST="$(bin_dir)"
    mkdir -p "$DEST"
    install -m 755 "$TMP/$ASSET" "$DEST/$CMD"
    say "Installed AppImage as $DEST/$CMD"
    case ":$PATH:" in *":$DEST:"*) ;; *) say "Add $DEST to your PATH to run '$CMD' from anywhere." ;; esac
    say "If it fails to start, install FUSE 2 (libfuse2) or run: APPIMAGE_EXTRACT_AND_RUN=1 $CMD"
}

OS="$(uname -s)"
ARCH="$(uname -m)"

case "$OS" in
Linux)
    case "$ARCH" in x86_64|amd64) ;; *) die "no prebuilt Linux package for $ARCH (x86_64 only)" ;; esac
    if [ "$FORCE_APPIMAGE" -eq 1 ]; then
        install_appimage
    elif command -v apt-get >/dev/null 2>&1 && command -v dpkg >/dev/null 2>&1; then
        ASSET="DefCode-$LABEL-$VERSION-amd64.deb"
        fetch "$ASSET"
        chmod 644 "$TMP/$ASSET"
        run_root apt-get install -y "$TMP/$ASSET"
    elif command -v dnf >/dev/null 2>&1; then
        ASSET="DefCode-$LABEL-$VERSION-x86_64.rpm"
        fetch "$ASSET"
        run_root dnf install -y "$TMP/$ASSET"
    elif command -v zypper >/dev/null 2>&1; then
        ASSET="DefCode-$LABEL-$VERSION-x86_64.rpm"
        fetch "$ASSET"
        run_root zypper --non-interactive --no-gpg-checks install --allow-unsigned-rpm "$TMP/$ASSET"
    elif command -v yum >/dev/null 2>&1; then
        ASSET="DefCode-$LABEL-$VERSION-x86_64.rpm"
        fetch "$ASSET"
        run_root yum install -y "$TMP/$ASSET"
    else
        say "No supported package manager found; using the AppImage instead."
        install_appimage
    fi
    ;;
Darwin)
    if [ "$EDITION" = "gui" ]; then
        case "$(uname -m)" in arm64) MAC_ARCH=ARM64 ;; *) MAC_ARCH=X64 ;; esac
        ASSET="DefCode-GUI-$VERSION.pkg"
        [ -n "$TAG_SUFFIX" ] || ASSET="DefCode-GUI-$VERSION-macOS-$MAC_ARCH.pkg"
        fetch "$ASSET"
        run_root installer -pkg "$TMP/$ASSET" -target /
        say "Installed defcode-desktop and defcode-pet into /usr/local/bin."
    else
        case "$(uname -m)" in arm64) MAC_ARCH=ARM64 ;; *) MAC_ARCH=X64 ;; esac
        ASSET="DefCode-$LABEL-macOS"
        case "$VERSION" in 0.2.*) ASSET="$ASSET-$MAC_ARCH" ;; esac
        fetch "$ASSET"
        chmod 755 "$TMP/$ASSET"
        DEST="${DEFCODE_BIN_DIR:-/usr/local/bin}"
        mkdir -p "$DEST" 2>/dev/null || true
        if [ -w "$DEST" ]; then install -m 755 "$TMP/$ASSET" "$DEST/$CMD"
        elif [ -z "${DEFCODE_BIN_DIR:-}" ] && command -v sudo >/dev/null 2>&1; then
            sudo mkdir -p "$DEST"; sudo install -m 755 "$TMP/$ASSET" "$DEST/$CMD"
        else
            DEST="$(bin_dir)"; mkdir -p "$DEST"; install -m 755 "$TMP/$ASSET" "$DEST/$CMD"
        fi
        say "Installed $DEST/$CMD"
    fi
    ;;
*) die "unsupported system: $OS (on Windows use get-defcode.ps1 or get-defcode.bat)" ;;
esac

say "Apply for DefCode Free AI: https://def-code-join.base44.app/"
say "Done. DefCode $LABEL $VERSION is installed (command: $CMD)."
if [ "$EDITION" != "lite" ]; then
    say "Note: DefCode $LABEL uses the DefCode Lite engine for AI requests. Install it with: get-defcode.sh lite"
fi
