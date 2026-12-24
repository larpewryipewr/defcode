> Helium Code 0.3.0 • [Current setup guide](../README.md). The following notes describe an earlier version.

# DefCode Full Rust Terminal UI 0.1.9

The Rust frontend provides a transcript that stays in terminal scrollback, a :history command, system-locale translations (English, Russian, Dutch, German, Spanish and French), and dark/light themes.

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

- :attach [PATH ...] — queue one or more files for the next prompt. Quote each path containing spaces. Omit the paths to enter them on the next line.
- :key — save a key in the system credential store for the configured provider and endpoint.
- :clear-attachments — remove queued attachments.
- :theme dark / :theme light — switch terminal theme.
- :model ID, :mode MODE, :settings, :pluginmenu, :sdk, :workspace PATH, :agent DESCRIPTION, :update, :help, :quit.

Supported attachments are handled by the Python engine: source/text files and supported office documents are extracted; PNG/JPG/WEBP/GIF images are sent to vision-capable providers; videos are sampled into up to four frames using FFmpeg. Install FFmpeg separately for video support.


## Separate desktop GUI

The windowed Rust application is in the repository's `desktop/` directory. It is a different target from this terminal client. Build it from the repository root with:

```sh
cargo build --release --manifest-path desktop/Cargo.toml
```


## Native Rust plugin manager

Use `:plugins` / `:pluginmenu` to view installed packages. `:plugins install FILE.DEF` imports a portable data-only DEF manifest; `:plugins install FILE.RUST` compiles Rust source into the user's plugin directory. Enable a plugin with `:plugins enable NAME`. Run a native plugin explicitly with `:plugins run NAME [ARGS]`; DefCode asks for a `RUN` confirmation because compiled plugins execute with the current user's permissions. `:plugins disable NAME` disables it. Python `.PY` plugins are a DefCode Lite feature, not a Rust Full plugin format.

The Rust terminal user interface and Rust plugin manager are native. In this release, provider requests and complex file extraction still use the installed DefCode Lite engine as a backend; this is not yet a completely independent Rust AI runtime.
