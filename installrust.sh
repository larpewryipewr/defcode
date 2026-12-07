#!/bin/sh
# Clone DefCode from GitHub and install the Rust terminal interface.
set -eu
REPO="https://github.com/larpewryipewr/defcode.git"
WORK_DIR="${DEFCODE_SOURCE_DIR:-$HOME/.cache/defcode-source}"
if ! command -v git >/dev/null 2>&1; then
  echo "Git is required. Install it with your system package manager." >&2; exit 1
fi
if ! command -v cargo >/dev/null 2>&1; then
  echo "Rust/Cargo is required. Install Rust from https://rustup.rs/ and retry." >&2; exit 1
fi
if [ -d "$WORK_DIR/.git" ]; then
  if [ -n "${DEFCODE_REF:-}" ]; then
    echo "DEFCODE_REF requires a fresh DEFCODE_SOURCE_DIR so the existing checkout keeps its branch and edits." >&2
    exit 1
  fi
  git -C "$WORK_DIR" pull --ff-only
else
  mkdir -p "$(dirname "$WORK_DIR")"
  git clone --depth 1 --branch "${DEFCODE_REF:-main}" "$REPO" "$WORK_DIR"
fi
cd "$WORK_DIR"
sh ./install.sh
sh ./rust.sh
printf '%s\n' "Free AI: defcode-rs free access"
LANG_TAG="${LC_ALL:-${LC_MESSAGES:-${LANG:-en}}}"
case "$LANG_TAG" in
  ru*) echo "Интерфейс DefCode Rust установлен. Запуск: ~/.local/bin/defcode-rs" ;;
  nl*) echo "DefCode Rust-interface geïnstalleerd. Start: ~/.local/bin/defcode-rs" ;;
  de*) echo "DefCode Rust-Oberfläche installiert. Start: ~/.local/bin/defcode-rs" ;;
  es*) echo "Interfaz Rust de DefCode instalada. Inicio: ~/.local/bin/defcode-rs" ;;
  fr*) echo "Interface Rust de DefCode installée. Lancement : ~/.local/bin/defcode-rs" ;;
  *) echo "DefCode Rust UI installed. Run: ~/.local/bin/defcode-rs" ;;
esac
