# DefCode 0.2.5 — Free Intelligence Update

**No personal API keys. More possibilities.**

DefCode is an AI coding assistant by Def Group, powered by AI and released under the MIT license. Full combines the native Rust desktop UI and terminal client. Lite is the Python CLI and shared desktop engine. DefCode Mobile 0.1.0 is a native Android client.

- [Free AI gateway, quotas, and API setup](docs/free-ai.md)
- [Unified build and installation notes](docs/release-0.2.5.md)
- [MCP configuration and tool discovery](docs/mcp.md)
- [Marketplace integration contract and legacy plugin formats](docs/marketplace.md)
- [Contributing and testing](CONTRIBUTING.md)

## [Releases](https://github.com/larpewryipewr/defcode/releases) - Desktop GUI, Desktop Core, Desktop Lite, Mobile

Linux · Windows · macOS · Android

The following sections document the existing 0.1.9 distribution as well as compatible commands.

<table><tr><td align="center"><img src="assets/defcode-dark.svg" alt="DefCode dark logo" width="420"></td><td align="center"><img src="assets/defcode-light.svg" alt="DefCode light logo" width="420"></td></tr></table>

DefCode is a cross-platform AI coding assistant with terminal clients and a native Rust desktop application for Linux and Windows, plus workspace scanning, SDK discovery and automatic project-file generation.

## DefCode 0.1.9 product split

This release distinguishes three clients:

- **DefCode Lite 0.1.9** — Python CLI and Python plugin runtime. Install with `./install.sh` or `install.ps1`.
- **DefCode Full 0.1.9-rust** — native Rust terminal client with its own `.RUST` plugin manager. Its current AI/provider and advanced file-extraction path still delegates to the installed Lite engine; the Rust client is not yet a completely independent AI runtime.
- **DefCode GUI 0.1.9** — native Rust desktop UI with a workspace/history rail, Aurora-style background, bottom navigation, native file picker and a Plugin Manager page.

### Files, usage and request statistics

Lite's attachment pipeline supports source/text files, PDFs (install the `pdf` extra), Microsoft Office files (`.docx`, `.pptx`, `.xlsx`), OpenDocument files (`.odt`, `.odp`, `.ods`), images and videos (FFmpeg needed to extract video frames). Attach files with `:attach PATH` in the CLI or `--attach PATH` in a one-shot command. The GUI and Pet use the same Lite attachment processor. Image/video understanding still depends on the selected model supporting visual input.

Each completed AI request displays duration and token usage. Provider-returned usage is displayed as an exact count. When a provider does not return token usage, Lite displays a `~` estimate based on text length; it is not a tokenizer-exact count. The time shown is the provider request duration.

### Desktop pet

The separate `defcode-pet` program shows an animated mascot in a borderless, translucent, always-on-top window. It moves around the current monitor, can be paused/resumed, reacts to clicks and request results, and accepts prompts plus file attachments. Request duration and token usage are shown with the answer. Some desktop compositors (notably configurations that restrict global window positioning) may limit automatic movement; this is a floating companion window, not a wallpaper process or a multi-monitor overlay.

Install/build:
- Linux/Fedora: `./rustapp.sh`
- Windows: `.\rustapp.ps1`
- Direct build: `cargo build --release --manifest-path desktop/Cargo.toml --bins`

### Plugin formats

- `.DEF` — portable JSON-only plugin with optional system prompt. Shared between Lite and Full. This format does not execute code.
- `.PY` — Python plugin for Lite; imported plugin entrypoint is Python code and runs with the current user's permissions.
- `.RUST` — Rust source plugin for Full; compiled locally with `rustc`, then run only when explicitly requested. Native plugins run with the current user's permissions.

Plugin repositories:
- Portable DEF plugins and schema: https://github.com/larpewryipewr/def
- Rust Full plugins: https://github.com/larpewryipewr/defrustplugin

Commands:
- Lite: `defcode plugins install ./plugin.def`, `defcode plugins enable plugin-name.def`, `defcode plugins uninstall plugin-name.def`
- Full: `:plugins install ./plugin.RUST`, `:plugins enable plugin-name`, `:plugins run plugin-name`

Code plugins are not sandboxed. Review source before enabling/running; native `.RUST` plugins require an explicit `RUN` confirmation.

### Installers and removal

- Release installers (all editions): `get-defcode.sh`, `get-defcode.bat`, `get-defcode.ps1` — see *Install from a release* below.
- Lite (from source): `install.sh`, `install.bat`, `install.ps1`
- Full (from source): `rust.sh`, `rust.ps1`
- GUI and Pet (from source): `rustapp.sh`, `rustapp.bat`, `rustapp.ps1`
- Uninstall: `uninstall.sh`, `uninstall.bat`, `uninstall.ps1`. Configuration is preserved by default; pass `--purge` (shell) or `-Purge` (PowerShell) to remove it too.

### Release packages

The release workflow creates three separate GitHub Releases:
- `v0.1.9` — DefCode Lite 0.1.9
- `v0.1.9-rust` — DefCode Full 0.1.9
- `v0.1.9-gui` — DefCode GUI 0.1.9

Every edition is published as proper Linux packages — `.deb` (Debian / Ubuntu), `.rpm` (Fedora / RHEL / openSUSE) and `.AppImage` (any distribution) — instead of a bare binary. Full also has an Arch `.pkg.tar.zst`. Windows gets `.exe` files (GUI, Full, Lite) and macOS gets a `.pkg` for the GUI plus binaries for Full and Lite. The GUI packages ship both `defcode-desktop` and `defcode-pet`; the GUI and Full editions use the DefCode Lite engine for AI requests, so install Lite too. Assets are generated by GitHub Actions and are only published once the workflow completes successfully.

### Install from a release

Pick an edition: `gui`, `full` or `lite`. The scripts download the latest release of that edition and install it.

Linux / macOS (Linux uses the `.deb` or `.rpm` for your distribution, otherwise the `.AppImage`; add `--appimage` to force the AppImage):

```sh
curl -fsSL https://raw.githubusercontent.com/larpewryipewr/defcode/main/get-defcode.sh | sh -s -- gui
```

Windows PowerShell:

```powershell
& ([scriptblock]::Create((irm https://raw.githubusercontent.com/larpewryipewr/defcode/main/get-defcode.ps1))) -Edition gui
```

Windows Command Prompt:

```bat
curl -fsSL -o get-defcode.bat https://raw.githubusercontent.com/larpewryipewr/defcode/main/get-defcode.bat
get-defcode.bat gui
```

Or run the scripts from a clone: `./get-defcode.sh full`, `.\get-defcode.ps1 -Edition lite`, `get-defcode.bat lite`.

Manual install of a downloaded package:

```sh
sudo apt install ./DefCode-GUI-0.1.9-amd64.deb        # Debian / Ubuntu
sudo dnf install ./DefCode-GUI-0.1.9-x86_64.rpm       # Fedora / RHEL
chmod +x DefCode-GUI-0.1.9-x86_64.AppImage && ./DefCode-GUI-0.1.9-x86_64.AppImage
```

Commands: GUI `defcode-desktop` (and `defcode-pet`), Full `defcode-rs`, Lite `defcode`. Remove a package with `sudo apt remove defcode-gui|defcode-full|defcode-lite` or `sudo dnf remove ...`; delete an AppImage by removing the file.

## What's new in 0.1.8

- Native Rust desktop GUI for Linux and Windows in `desktop/` (separate from terminal UI).
- Aurora-inspired background, history sidebar, bottom navigation, prompt composer, dark/light themes and six languages.
- Multi-file attachments from a native file picker; existing DefCode attachment handling processes text, PDFs, office docs, photos and videos (FFmpeg required for video frames).
- GUI settings reuse the terminal provider/model config. Session-entered API keys are not written to disk.
- New GitHub Actions workflow builds desktop binaries for Windows and Linux.

## What's new in 0.1.7

- GitHub-cloning Rust installer (`installrust.sh`) with a clone → install → build flow.
- System-locale translations for English, Russian, Dutch, German, Spanish and French across shell, PowerShell and Rust terminal UI.
- Split history/chat terminal layout, dark/light themes and text/document/image/video attachments in Rust UI.
- Dark and light SVG logos in `assets/`.

- Corrected terminal branding: the startup name is DefCode.
- Improved provider and workspace settings.
- Providers: Ollama, OpenAI / ChatGPT API, Claude Platform, GLM / Z.ai, OpenRouter and Kimi / Moonshot.
- Custom provider support for OpenAI-compatible Chat Completions endpoints. Custom Anthropic-compatible endpoints are planned for a later version; the built-in Claude Platform provider remains available.
- REPL aliases using :, / and ! for model, mode, settings, plugin manager, update, SDK scan and workspace agent.
- Workspace agent scans the selected project, detects SDKs and writes generated files into a new DefCodeProjects subfolder.
- Safety gate blocks destructive command names, shell chaining, redirection and shell expansion. DefCode does not execute arbitrary system commands.
- Rust terminal UI for Windows and Linux, with .exe, .deb and .rpm build workflows.

## Install the Python engine

Python 3.11 or newer is required.

### Linux, macOS and FreeBSD

~~~sh
git clone https://github.com/larpewryipewr/defcode.git
cd defcode
chmod +x install.sh
./install.sh
~~~

One-line shell install:

~~~sh
curl -fsSL https://raw.githubusercontent.com/larpewryipewr/defcode/main/install.sh | sh
~~~

### Windows PowerShell

~~~powershell
git clone https://github.com/larpewryipewr/defcode.git
cd defcode
powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1
~~~

### Windows CMD

~~~bat
git clone https://github.com/larpewryipewr/defcode.git
cd defcode
install.bat
~~~

Installers create a dedicated virtual environment and do not request or store API key values. Default locations:

- Unix-like systems: ~/.local/share/defcode/venv
- Windows: %LOCALAPPDATA%\DefCode\venv

After installation:

~~~bash
defcode --version
defcode setup
defcode doctor
defcode
~~~

For video frame extraction, install FFmpeg separately. For PDF extraction, install the optional package with pip in the DefCode environment.

## Providers and API keys

| Provider | API protocol | Base URL | Environment variable |
|---|---|---|---|
| Ollama | Native Ollama | http://localhost:11434 | No key by default |
| OpenAI / ChatGPT models | OpenAI Chat Completions | https://api.openai.com/v1 | OPENAI_API_KEY |
| Claude Platform | Anthropic Messages | https://api.anthropic.com | ANTHROPIC_API_KEY |
| GLM / Z.ai | OpenAI-compatible | https://api.z.ai/api/paas/v4 | ZAI_API_KEY |
| OpenRouter | OpenAI-compatible | https://openrouter.ai/api/v1 | OPENROUTER_API_KEY |
| Kimi / Moonshot | OpenAI-compatible | https://api.moonshot.ai/v1 | KIMI_API_KEY |
| Local OpenAI-compatible server | OpenAI-compatible | Your server URL | OPENAI_COMPATIBLE_API_KEY |
| Custom API | OpenAI-compatible | Your endpoint URL | Your chosen variable name |

Select a provider in the settings menu. Enter the exact model ID supported by that provider.

The ChatGPT consumer subscription is not an API key: OpenAI API access and billing are configured separately. Claude Platform uses Anthropic's Messages API.

GitHub Models is not an AI provider in this release. GitHub retired the Models playground, catalog and inference API on July 30, 2026. GitHub repository integration remains available as a separate plugin.

### Custom OpenAI-compatible API

Inside DefCode:

~~~text
:settings
4. Add custom API provider
~~~

Enter a display name, Base URL, API-key environment variable name and model ID. The custom endpoint must implement the OpenAI Chat Completions request and response format.

Example environment variables:

~~~powershell
$env:OPENROUTER_API_KEY = "your-key"
~~~

~~~sh
export OPENROUTER_API_KEY="your-key"
~~~

Run `:key` inside Lite or Full, or enter the key in GUI Settings and click Save settings. DefCode stores it in Windows Credential Manager, macOS Keychain or the Linux Secret Service. On Linux, unlock a Secret Service wallet first. Saved keys are scoped to the provider and endpoint. Environment variables take precedence.

In either terminal, use `:attach "notes from today.md" src/main.rs` to queue several files for your next prompt. Entering `:attach` alone prompts for paths. Use `:clear-attachments` to empty the queue.

## Terminal commands

All interactive aliases accept :, / and !.

| Action | Command examples |
|---|---|
| Change model | :model MODEL_ID, /model MODEL_ID, !model MODEL_ID |
| Change mode | :mode Max, /mode Max, !mode Max |
| Settings | :settings, /settings, !settings |
| Plugin manager | :pluginmenu, /pluginmenu, !pluginmenu |
| Update | :update, /update, !update |
| Select workspace | :workspace PATH |
| Discover SDKs | :sdk |
| Automatic project creation | :agent DESCRIPTION |
| Check a proposed command | :cmdcheck COMMAND |

Available response modes: Mini (512), Small (1024), Medium (2048), Large (4096) and Max (8192) output tokens, subject to provider limits.

## Workspace agent and SDK discovery

Select the project folder:

~~~bash
defcode workspace ./my-project
defcode sdk
defcode agent "Create an Android application with a settings screen" --workspace ./my-project
~~~

Or use the interactive terminal:

~~~text
:workspace ./my-project
:sdk
:agent Create a small Rust CLI that reads a JSON file
~~~

DefCode detects SDK tools from PATH and common environment variables, including Rust/Cargo, Android platform tools and SDK paths, Java/JDK, Gradle, Node.js, Python, FFmpeg, Go, .NET and CMake.

The workspace agent reads source/configuration files from the selected directory, skips known dependency/build folders and common secret files, then writes a new project under:

~~~text
<workspace>/DefCodeProjects/<generated-project>/
~~~

Existing generated projects are not overwritten. The model chooses project structure and references the SDKs found on the computer. SDK discovery checks paths and environment variables; it does not run SDK binaries automatically.

### Safety boundary

DefCode 0.1.7 creates and reads files inside the selected workspace. It does not execute generated programs or arbitrary shell commands. The command guard blocks destructive operations such as sudo, rm, del, disk formatting, shutdown/reboot commands, shell expansion, pipes, redirection and command chaining. A recognized build/test command is only classified as a candidate; this release does not launch it automatically.

Use :cmdcheck to see how a proposed command is classified. Do not put credentials, private keys or production secrets in a project folder that you ask an AI provider to scan.

## Rust terminal UI

The Rust frontend provides a native Rust terminal prompt, a scrollable terminal transcript, a :history command, dark/light color themes and safe argument-vector delegation to the DefCode Python engine. The Python engine still performs AI requests, file generation and provider handling; the Rust binary is the terminal UI/launcher, not a fully independent rewrite of the AI backend.

### Linux

~~~sh
git clone https://github.com/larpewryipewr/defcode.git
cd defcode
chmod +x installrust.sh
./installrust.sh
~~~

Alternatively run `sh installrust.sh`. The script clones or updates the source under `~/.cache/defcode-source`, installs the Python engine, then builds the Rust frontend. From a fresh Fedora/Linux terminal the full sequence is `git clone https://github.com/larpewryipewr/defcode.git && cd defcode && chmod +x installrust.sh install.sh rust.sh && ./installrust.sh`.

Requires Rust/Cargo and Git. The script builds the Rust frontend, installs it under the user data directory and creates the defcode-rs launcher in ~/.local/bin.

### Windows

~~~powershell
.\rust.ps1
~~~

Requires Rust/Cargo and Git. It builds defcode-rs.exe and installs it under the user Programs directory. The Python engine must also be installed.

Rust UI commands include `:attach PATH`, `:clear-attachments`, `:theme dark|light`, `:model`, `:mode`, `:settings`, `:pluginmenu`, `:sdk`, `:workspace`, `:agent`, `:update`, `:chat` and `:quit`. Attach one or more files before sending the next message: `:attach ./notes.md`, `:attach \"./My Folder/photo.png\"`, or `:attach ./clip.mp4`. Text/source files and supported office documents are extracted as text; images (PNG, JPG, WEBP, GIF) are sent to vision-capable providers; videos (MP4, MOV, MKV, WEBM, AVI and related formats) use FFmpeg to extract up to four frames. Install FFmpeg separately for video. Use `:clear-attachments` to remove queued files. Quote paths containing spaces.

### Build artifacts

GitHub Actions has a Rust UI workflow for:

- Windows: defcode-rs.exe
- Ubuntu Linux: release binary, .deb and .rpm packages

Open Actions → Rust UI builds → the latest run → Artifacts to download the builds. The binaries are generated by GitHub Actions; they are not checked into the source repository.

## GitHub plugin

GitHub repository features are provided by the read-only GitHub plugin in:

https://github.com/larpewryipewr/defcode-plugin/tree/main/examples/github

Install it from a local clone:

~~~bash
git clone https://github.com/larpewryipewr/defcode-plugin.git
defcode plugins install ./defcode-plugin/examples/github
defcode plugins enable github
~~~

Commands:

~~~text
:pluginmenu
:github help
:github repo OWNER/REPO
:github issues OWNER/REPO
:github commits OWNER/REPO 5
:github file OWNER/REPO README.md
:github search rust terminal
~~~

Public repositories can be read without a token within GitHub's unauthenticated API limits. Set GITHUB_TOKEN or GH_TOKEN in the operating system environment for private repositories. The first plugin version uses read-only GET requests.

## Generate a program or project

~~~bash
defcode create ready "Create a desktop timer"
defcode create project "Create a notes application with search"
~~~

The classic create command writes into defcode-output. The agent command uses the selected workspace and writes into DefCodeProjects.

## Update

~~~bash
defcode update
~~~

Inside the terminal use :update, /update or !update. The updater downloads the official main-branch source, validates the archive structure and reinstalls DefCode in the same Python environment. Restart DefCode after a successful update.

## Development and tests

~~~bash
python -m pip install -e .
python -m unittest discover -s tests -v
cargo check --manifest-path rust/Cargo.toml
~~~

Python CI runs on Windows, Linux and macOS. Rust UI builds run on Windows and Ubuntu Linux. FreeBSD is supported for the Python source install; the Rust packaging workflow does not produce a FreeBSD binary.

## Security notes

- API keys come from environment variables or the operating system credential store.
- Workspace scans skip common credential files and dependency/build directories.
- Generated paths are relative and checked against traversal.
- Generated files are never executed automatically.
- Plugins run with the current user's permissions and are not sandboxed. Review plugin source before enabling.


## Native desktop application (Rust)

The repository now includes a separate, windowed Rust application. It is not the terminal interface and does not open a terminal window. The desktop UI is implemented with eframe/egui and has sidebar navigation for Chat, History, Plugins and Settings, a model indicator and a prompt composer.

### Build on Linux or Windows

```sh
cargo build --release --manifest-path desktop/Cargo.toml
```

The binary is `desktop/target/release/defcode-desktop` on Linux and `desktop/target/release/defcode-desktop.exe` on Windows. The GitHub Actions workflow named **Desktop builds** also creates downloadable binaries for both systems.

The GUI reuses the configured DefCode engine for AI requests and the same provider/model configuration as the terminal client. It launches the engine with argument arrays rather than a shell. Use `DEFCODE_ENGINE` to point to a non-standard engine executable. GUI Settings saves keys in the operating system credential store.

The native file picker supports multiple files. Existing DefCode attachment processing handles supported text and office files, PDFs, photos and videos; video-frame extraction requires FFmpeg. Image understanding depends on the selected provider/model supporting image input.
