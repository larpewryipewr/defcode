# Helium Code 0.3.0.1

- New provider **Puter.js**: GPT-6 Luna, Claude Sonnet 5.6 and Claude Haiku 5.5.
- Modes `low`, `medium`, `high`, `xhigh`, `max` (reasoning effort) in the terminal and Desktop GUI.
- Puter budget of 750,000 tokens per 5 hours, counted on this computer.
- GitHub in the terminal: browse repositories, add files, issues and PRs to the chat, clone, create issues and PRs with confirmation.

# Helium Code 0.3.0

Graphite theme, snowflake launcher icons, shared terminal menu and guided provider setup, session switching, project notes, desktop shortcuts and a compact Android chat. Legacy commands and settings paths are retained.

# DefCode 0.2.5 — Free Intelligence Update

- Link the invitation portal from CLI, Desktop, Mobile, and release notes. Prefer the verified GLM 5.3 Flash, DeepSeek V4 Flash 0731, and Qwen model IDs.
- Add a hosted OpenRouter gateway with provisioned invitations, streaming text, catalog discovery, exact usage reconciliation and SQLite quotas.
- Add native Desktop onboarding, session history, theme and credential settings, server quota indicators and dialogs, model switching, and cancellation.
- Add endpoint-scoped key storage for gateway invitations, local project notes and DEFCODE.md context, and Ask, Plan, Review and Debug interactions.
- Add DeepSeek, Gemini, Qwen and LM Studio provider profiles and Normal/Pro budgets. Keep the legacy budget values.
- Add an Android Material 3 client with gateway or custom API chat, settings, encrypted credentials, text attachments, local notes and system speech recognition.
- Add MCP server configuration and tool discovery, explicit Marketplace catalog and checked DEF installation, provider model listing, and workspace Git diff.
- Compile standalone Rust plugins with the standard .rs extension and an explicit confirmation. Keep compatibility with .RUST.
- Build a single release draft containing the verified desktop and APK artifacts. Preserve existing published edition-specific releases.

## 0.1.9

- Split product naming: DefCode Lite 0.1.9 (Python CLI), DefCode Full 0.1.9 (Rust terminal frontend), and DefCode GUI 0.1.9.
- Add request timing and provider-reported input/output token usage; approximate counts are marked with ~ when the provider omits usage.
- Add portable data-only .DEF plugins shared by Lite and Full.
- Add standalone .PY plugin import and uninstall support in Lite; code plugins remain unsandboxed.
- Add native Rust Full plugin manager for .DEF and locally compiled .RUST plugins, with an explicit confirmation before native plugin execution.
- Add GUI Plugin Manager page and improve the desktop history rail and navigation.
- Add the animated DefCode Pet companion window with prompt input and file attachments.
- Add .sh/.bat/.ps1 uninstallers and rustapp installer entry points.
- Add cross-platform release workflows and packaging definitions for Debian, RPM, Arch, Windows and macOS.

# Changelog

## 0.1.8

- Add a native Rust desktop GUI for Linux and Windows, separate from the terminal clients.
- Add Aurora-inspired ambient background, left history rail, bottom navigation and AI prompt composer.
- Add dark/light themes, automatic system-language detection and six UI languages.
- Add native multi-file picker and forward selected text, document, image and video attachments to the DefCode engine.
- Add shared provider/model settings and session-only API-key entry; API key values are never written to config files.
- Add a separate GitHub Actions workflow to build Linux and Windows desktop binaries.
- Replace the Python and Rust terminal startup marks with the requested block ASCII art.

## 0.1.7

- Add GitHub-cloning Rust installer instructions and align the Rust install scripts.
- Localize Unix and Windows installers using the system language: English, Russian, Dutch, German, Spanish and French.
- Refresh the Rust terminal ASCII startup mark and version branding.
- Keep the split history/chat layout and dark/light themes; document the terminal UI workflow.
- Document text, office document, image and video attachments from both Python and Rust terminal entry points.
- Bump Python and Rust package metadata to 0.1.7.

## 0.1.6

- Add GitHub-cloning Rust installer (installrust.sh).
- Add system-locale translations for English, Russian, Dutch, German, Spanish and French.
- Add split history/chat terminal layout, dark/light themes and file/photo/video attachments in Rust UI.
- Add dark and light SVG logos in assets/.
- Improve provider and workspace settings, SDK discovery and automatic project-file generation.
- Add command classification for destructive commands, shell chaining and redirection.
