# DefCode Desktop 0.1.9

Native desktop GUI written in Rust with eframe/egui. It is a separate application from the terminal UI and builds for Linux and Windows.

## Build

Install Rust stable, then from the repository root:

```sh
cargo build --release --manifest-path desktop/Cargo.toml
```

Binary:
- Linux: `desktop/target/release/defcode-desktop`
- Windows: `desktop/target/release/defcode-desktop.exe`

## Run

Install the DefCode Python engine first using `install.sh` (Linux) or `install.ps1` (Windows). Then launch the desktop binary. The GUI invokes `defcode ask` using an argument array (never through a shell) and reuses the active provider configuration and environment variables.

You can override engine discovery with `DEFCODE_ENGINE=/path/to/defcode`.

## Features

- Native window and GPU-rendered interface; no browser or terminal window is required.
- Aurora-inspired ambient background, left-side history column, bottom navigation, and prompt composer.
- Dark/light themes; system-language detection for English, Russian, Dutch, German, Spanish and French.
- Multiple file attachments through native file picker. Text, PDFs, office docs, photos and videos are passed to the existing attachment processor; video frame extraction requires FFmpeg.
- Provider/model settings are stored in the same DefCode config file as the terminal client.
- API keys are never written to config.json. The password field in Settings applies a key to the current GUI session only; for persistence, configure the provider's environment variable in your OS user environment.

## Design references

The interface adapts the visual ideas of Aurora Background, Bottom Nav Bar and AI Prompt Box from 21st.dev to a native Rust/egui implementation. The original components are React/Tailwind-based and are not directly embedded in this native application.


## Install and create launchers

After installing the DefCode Python engine and Rust stable:

### Fedora / Linux

From the repository root:

```sh
chmod +x desktop/install-desktop.sh
./desktop/install-desktop.sh
```

This builds the native GUI, installs it to `~/.local/bin/defcode-desktop`, and creates a `.desktop` launcher in `~/.local/share/applications` so it appears in the desktop app menu. It also installs a simple SVG application icon.

### Windows

Open PowerShell in the repository root:

```powershell
.\desktop\install-desktop.ps1
```

This builds the GUI, installs it under `%LOCALAPPDATA%\Programs\DefCode`, and creates shortcuts on the Desktop and in the Start Menu.


## DefCode Pet

The `defcode-pet` companion is a separate always-on-top native window with a small animated mascot. It accepts a typed prompt and optional file attachments, sends them to DefCode Lite's configured AI engine, and displays the answer and request metrics. The window can be dragged around the desktop. On Wayland, compositor policies may limit its always-on-top behavior.

Build both binaries with `cargo build --release --manifest-path desktop/Cargo.toml --bins`. Use `./rustapp.sh` on Linux or `./rustapp.ps1` on Windows to install the GUI and Pet shortcuts.

The native GUI Plugin Manager installs `.DEF` and `.PY` through DefCode Lite, and delegates `.RUST` installation to the DefCode Full command when `defcode-rs` is installed.
