# DefCode 0.1.8

<table><tr><td align="center"><img src="assets/defcode-dark.svg" alt="DefCode dark logo" width="420"></td><td align="center"><img src="assets/defcode-light.svg" alt="DefCode light logo" width="420"></td></tr></table>

DefCode is a cross-platform AI coding assistant with terminal clients and a native Rust desktop application for Linux and Windows, plus workspace scanning, SDK discovery and automatic project-file generation.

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

DefCode stores the environment variable name, never the secret value.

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

The Rust frontend provides a native Rust terminal prompt, a left history column, a right chat/welcome panel, dark/light color themes and safe argument-vector delegation to the DefCode Python engine. Its startup banner uses a compact ASCII face inspired by the supplied logo. The Python engine still performs AI requests, file generation and provider handling; the Rust binary is the terminal UI/launcher, not a fully independent rewrite of the AI backend.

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

- API key values come from environment variables, not config.json.
- Workspace scans skip common credential files and dependency/build directories.
- Generated paths are relative and checked against traversal.
- Generated files are never executed automatically.
- Plugins run with the current user's permissions and are not sandboxed. Review plugin source before enabling.


## Native desktop application (Rust)

The repository now includes a separate, windowed Rust application. It is not the terminal interface and does not open a terminal window. The desktop UI is implemented with eframe/egui and has an Aurora-inspired backdrop, a left history column, bottom navigation and an AI prompt composer.

### Build on Linux or Windows

```sh
cargo build --release --manifest-path desktop/Cargo.toml
```

The binary is `desktop/target/release/defcode-desktop` on Linux and `desktop/target/release/defcode-desktop.exe` on Windows. The GitHub Actions workflow named **Desktop builds** also creates downloadable binaries for both systems.

The GUI reuses the configured DefCode engine for AI requests and the same provider/model configuration as the terminal client. It launches the engine with argument arrays rather than a shell. Use `DEFCODE_ENGINE` to point to a non-standard engine executable. API keys entered in the GUI are held for that app session only; they are not saved to `config.json`.

The native file picker supports multiple files. Existing DefCode attachment processing handles supported text and office files, PDFs, photos and videos; video-frame extraction requires FFmpeg. Image understanding depends on the selected provider/model supporting image input.

### 21st.dev-inspired layout

The GUI adapts the design ideas of [Aurora Background](https://21st.dev/@manuarora700/components/aurora-background), [Bottom Nav Bar](https://21st.dev/@arunachalam/components/bottom-nav-bar) and [AI Prompt Box](https://21st.dev/@jahed/components/ai-prompt-box) to a native Rust/egui application. These linked components are React/Tailwind components, so their web source is not embedded in the Rust application.
