# DefCode Rust Terminal UI 0.1.8

The Rust frontend provides a split terminal layout with a history column and chat panel, a compact ASCII face mark, system-locale translations (English, Russian, Dutch, German, Spanish and French), and dark/light themes.

It delegates AI requests and attachment processing to the DefCode Python engine using argument arrays; it does not interpret chat text as shell commands or invoke a command shell.

## Install from GitHub on Linux

~~~sh
git clone https://github.com/larpewryipewr/defcode.git
cd defcode
chmod +x installrust.sh install.sh rust.sh
./installrust.sh
~~~

The installer clones or updates the source in ~/.cache/defcode-source, installs the Python engine and builds/installs defcode-rs. Requires Git, Rust/Cargo and Python 3.11+.

## Manual build

~~~sh
cargo build --release
./target/release/defcode-rs
~~~

## Commands

- :attach PATH — queue a file or image/video for the next prompt. Quote paths with spaces.
- :clear-attachments — remove queued attachments.
- :theme dark / :theme light — switch terminal theme.
- :model ID, :mode MODE, :settings, :pluginmenu, :sdk, :workspace PATH, :agent DESCRIPTION, :update, :help, :quit.

Supported attachments are handled by the Python engine: source/text files and supported office documents are extracted; PNG/JPG/WEBP/GIF images are sent to vision-capable providers; videos are sampled into up to four frames using FFmpeg. Install FFmpeg separately for video support.


## Separate desktop GUI

The windowed Rust application is in the repository's `desktop/` directory. It is a different target from this terminal client. Build it from the repository root with:

```sh
cargo build --release --manifest-path desktop/Cargo.toml
```
