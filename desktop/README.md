# DefCode Desktop 0.1.8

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
