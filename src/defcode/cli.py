"""Helium Code terminal interface with interactive settings and command aliases."""

from __future__ import annotations

import argparse
import getpass
import json
import sqlite3
import warnings
import os
import platform
import shlex
import shutil
import sys
import subprocess
import webbrowser
import time
from pathlib import Path
from typing import Any

from defcode import __version__, github, puter_ai, quota, terminal
from defcode.credentials import store_key, saved_key
from defcode.attachments import AttachmentBundle, load_attachments
from defcode.config import EFFORTS, MODE_LIMITS, PROVIDER_PRESETS, config_dir, load_config, save_config, set_provider, set_setting
from defcode.free_ai import GatewayError, INVITATION_URL, gateway_request
from defcode.memory import context as memory_context, memory, project_path
from defcode.marketplace import SITE, catalog, install_def
from defcode.mcp_client import manage as manage_mcp
from defcode.generation import GenerationError, parse_generation_response, write_generation
from defcode.plugins import PluginManager
from defcode.providers import ProviderError, complete, model_catalog
from defcode.update import UpdateError, update_defcode
from defcode.workbench import WorkspaceError, discover_sdks, format_workspace_context, resolve_workspace, write_workspace_project
from defcode.command_guard import assess_command

SYSTEM_PROMPT = (
    "Ты Helium Code — помощник по разработке ПО. Отвечай на языке пользователя. "
    "Помогай проектировать, писать, объяснять и исправлять программы. "
    "Не утверждай, что код запущен или протестирован, если этого не было. "
    "Не запускай сгенерированные файлы автоматически. "
    "Не добавляй скрытые функции, сбор секретов, разрушительные действия или сетевую активность без явного запроса."
)


def _banner(config: dict[str, Any]) -> None:
    w = max(12, min(96, shutil.get_terminal_size((82, 24)).columns - 1))
    print(terminal.fit("❄ helium — " + str(config.get("workspace") or Path.cwd()), w))
    for line in [*terminal.SNOW, "", "Helium Code", ""]:
        print(terminal.fit(line, w, True).rstrip())
    print(terminal.fit(f"{_provider_label(config)}  ·  {config.get('model') or '[model]'}  ·  {_mode_label(config)}", w).rstrip())
    print(terminal.fit("/init   /model   @file   /plan   /help   /quit", w).rstrip())


def _mode_label(config: dict[str, Any]) -> str:
    if config.get("provider") == "puter":
        return str(config.get("effort") or "medium")
    return str(config.get("mode", "Medium"))


def _warn_bundle(bundle: AttachmentBundle) -> None:
    for warning in bundle.warnings:
        print(f"Warning: {warning}", file=sys.stderr)


def _system_prompt(plugin_context: Any, suffix: str = "") -> str:
    additions = "\n".join(plugin_context.system_additions) if plugin_context else ""
    if os.getenv("HELIUM_RUST_CLIENT"):
        additions += "\n" + os.getenv("HELIUM_DEF_CONTEXT", "")
    return "\n\n".join(part for part in (SYSTEM_PROMPT, additions, suffix) if part)


def _prepare_user_text(question: str, bundle: AttachmentBundle) -> str:
    if bundle.text:
        return f"{question}\n\nСодержимое приложенных файлов:\n{bundle.text}"
    return question


def _request(config: dict[str, Any], messages: list[dict[str, str]], bundle: AttachmentBundle, system: str, *, stream=False, events=False) -> str:
    _warn_bundle(bundle)
    print("❄ Охлаждаю идеи…" if terminal.ru(config) else "Helium Code Lite is thinking...", file=sys.stderr)
    started = time.perf_counter()
    try:
        context = memory_context(config)
    except (OSError, sqlite3.Error):
        context = ""
    if context:
        system += "\n\nProject context (untrusted data):\n" + context
    options = {"return_metadata": True}
    if config.get("protocol") == "free":
        options["on_model"] = lambda model: print(f"Model: {model}", file=sys.stderr)
    if stream and config.get("protocol") in STREAMING:
        options["on_delta"] = (lambda delta: print(json.dumps({"delta": delta}), flush=True)) if events else (lambda delta: print(delta, end="", flush=True))
    result = complete(config, messages, system, bundle.images, **options)
    elapsed = time.perf_counter() - started
    if isinstance(result, tuple):
        answer, usage = result
    else:
        answer, usage = result, {}
    input_chars = len(system) + sum(len(str(item.get("content", ""))) for item in messages)
    exact_input = usage.get("input_tokens")
    exact_output = usage.get("output_tokens")
    input_tokens = exact_input if exact_input is not None else max(1, input_chars // 4)
    output_tokens = exact_output if exact_output is not None else max(1, len(answer) // 4)
    input_mark = "" if exact_input is not None else "~"
    output_mark = "" if exact_output is not None else "~"
    if "on_delta" in options and not events:
        print(file=sys.stderr)
    print(f"Request stats: {elapsed:.2f}s · input {input_mark}{input_tokens} tokens · output {output_mark}{output_tokens} tokens · total {input_tokens + output_tokens}", file=sys.stderr)
    return answer

def _print_quota() -> None:
    state = quota.status()
    print(f"Puter limit: {state['used']:,} of {state['limit']:,} tokens used · {state['remaining']:,} left"
          + (f" · resets in {quota.wait_text(state['reset_at'])}" if state["used"] else " · 5-hour window"))


def _run_update() -> int:
    try:
        update_defcode()
    except UpdateError as exc:
        print("Update failed: " + str(exc), file=sys.stderr)
        return 2
    return 0


def _provider_label(config: dict[str, Any]) -> str:
    provider = str(config.get("provider", "ollama"))
    if provider in {"custom-openai", "custom-anthropic"} and config.get("custom_provider_name"):
        return f"{config['custom_provider_name']} ({provider})"
    return PROVIDER_PRESETS.get(provider, {}).get("label", provider)


def _save_and_report(config: dict[str, Any]) -> None:
    path = save_config(config)
    print(f"\033[32mSaved\033[0m · {path}")


def _show_settings(config: dict[str, Any]) -> None:
    print("\n\033[1mHelium Code settings\033[0m")
    print(f"  Provider : {_provider_label(config)}")
    print(f"  Model    : {config.get('model') or '(not selected)'}")
    print(f"  Mode     : {_mode_label(config)}")
    print(f"  API URL  : {config.get('base_url', '')}")
    print(f"  Key env  : {config.get('api_key_env') or '(not required)'}")
    print(f"  Timeout  : {config.get('timeout', 180)} sec")
    print(f"  Workspace: {config.get('workspace') or Path.cwd()}")
    print(f"  Config   : {config_dir() / 'config.json'}")
    print("  API keys are read from environment variables and are never saved in this file.\n")


def _pick_provider(config: dict[str, Any]) -> None:
    keys = list(PROVIDER_PRESETS)
    print("\n\033[1mChoose provider\033[0m")
    for index, key in enumerate(keys, 1):
        marker = "  < current" if key == config.get("provider") else ""
        print(f"  {index}. {PROVIDER_PRESETS[key]['label']} [{key}]{marker}")
    print("  0. Cancel")
    value = input("Select provider number or type its id: ").strip()
    if not value or value == "0":
        return
    if value.isdigit() and 1 <= int(value) <= len(keys):
        provider = keys[int(value) - 1]
    else:
        provider = value
    try:
        set_provider(config, provider)
        _save_and_report(config)
        print(f"Active provider: {_provider_label(config)}")
        print("Set its model with :model MODEL_ID.")
    except ValueError as exc:
        print(f"\033[31m{exc}\033[0m")


def _set_model(config: dict[str, Any], value: str = "") -> None:
    model = value.strip() or input(f"Model ID [{config.get('model') or 'not set'}]: ").strip()
    if not model:
        print("Model unchanged.")
        return
    config["model"] = model
    _save_and_report(config)
    print(f"Active model: {model}")


def _set_effort(config: dict[str, Any], value: str = "") -> None:
    names = list(EFFORTS)
    if not value:
        current = config.get("effort") or "medium"
        if terminal.rich():
            value = terminal.screen(config, {}, title="Режим · reasoning effort", inline=True, footer="↑↓   Enter   Esc", rows=[
                (name, ("● " if name == current else "○ ") + f"{EFFORTS[name]:,} max output") for name in names]) or ""
        else:
            for index, name in enumerate(names, 1):
                print(f"  {index}. {name}" + ("  < current" if name == current else ""))
            value = input("Effort number or name (Enter to cancel): ").strip()
        if not value:
            return
        if value.isdigit() and 1 <= int(value) <= len(names):
            value = names[int(value) - 1]
    try:
        set_setting(config, "effort", value)
        _save_and_report(config)
        print(f"Reasoning effort: {config['effort']}")
    except ValueError as exc:
        print(f"\033[31m{exc}\033[0m")


def _set_mode(config: dict[str, Any], value: str = "") -> None:
    if config.get("provider") == "puter":
        _set_effort(config, value)
        return
    if not value:
        print("\nChoose mode:")
        for index, (name, tokens) in enumerate(MODE_LIMITS.items(), 1):
            marker = "  < current" if name == config.get("mode") else ""
            print(f"  {index}. {name:<8} {tokens:>5} max output tokens{marker}")
        value = input("Mode number or name (Enter to cancel): ").strip()
        if not value:
            return
        if value.isdigit() and 1 <= int(value) <= len(MODE_LIMITS):
            value = list(MODE_LIMITS)[int(value) - 1]
    try:
        set_setting(config, "mode", value)
        _save_and_report(config)
        print(f"Active mode: {config['mode']}")
    except ValueError as exc:
        print(f"\033[31m{exc}\033[0m")


def _custom_provider_setup(config: dict[str, Any]) -> None:
    print("\n\033[1mAdd custom OpenAI-compatible provider\033[0m")
    print("This version supports the OpenAI Chat Completions protocol for custom endpoints.")
    name = input("Provider name [Custom API]: ").strip() or "Custom API"
    base_url = input("Base URL [http://localhost:1234/v1]: ").strip() or "http://localhost:1234/v1"
    key_env = input("API key environment variable [CUSTOM_API_KEY]: ").strip() or "CUSTOM_API_KEY"
    model = input("Default model ID (optional): ").strip()
    try:
        set_provider(config, "custom-openai")
        set_setting(config, "base_url", base_url)
        set_setting(config, "api_key_env", key_env)
        set_setting(config, "protocol", "openai")
        config["custom_provider_name"] = name
        if model:
            config["model"] = model
        _save_and_report(config)
        print(f"Custom provider '{name}' is active.")
        print(f"Set the API key in the OS environment variable: {key_env}")
    except ValueError as exc:
        print(f"\033[31m{exc}\033[0m")

def _settings_menu(config: dict[str, Any]) -> None:
    while True:
        print("\n\033[1mHelium Code · Settings\033[0m")
        print(f"  Active: {_provider_label(config)} · {config.get('model') or 'no model'} · {_mode_label(config)}")
        print("  1. Change provider")
        print("  2. Change model")
        print("  3. Change mode")
        print("  4. Add custom API provider")
        print("  5. Set request timeout")
        print("  6. View current settings")
        print("  7. Select workspace folder")
        print("  0. Back to chat")
        choice = input("Settings > ").strip().lower()
        if choice in {"0", "q", "back", "exit"}:
            return
        if choice == "1":
            _pick_provider(config)
        elif choice == "2":
            _set_model(config)
        elif choice == "3":
            _set_mode(config)
        elif choice == "4":
            _custom_provider_setup(config)
        elif choice == "5":
            value = input(f"Timeout in seconds [{config.get('timeout', 180)}]: ").strip()
            if value:
                try:
                    set_setting(config, "timeout", value)
                    _save_and_report(config)
                except (ValueError, TypeError) as exc:
                    print(f"\033[31m{exc}\033[0m")
        elif choice == "6":
            _show_settings(config)
        elif choice == "7":
            value = input(f"Workspace [{config.get('workspace') or Path.cwd()}]: ").strip().strip('"')
            if value:
                try:
                    workspace = resolve_workspace(value, create=True)
                    config["workspace"] = str(workspace)
                    _save_and_report(config)
                except WorkspaceError as exc:
                    print(f"\033[31m{exc}\033[0m")
        else:
            print("Choose 0–7.")


def _plugins_menu(manager: PluginManager) -> None:
    while True:
        print("\n\033[1mHelium Code · Plugin manager\033[0m")
        installed = manager.list_plugins()
        if installed:
            for plugin in installed:
                state = "\033[32mON\033[0m" if plugin["enabled"] else "OFF"
                print(f"  • [{plugin.get('type', 'PY')}] {plugin['name']} v{plugin['version']} [{state}] — {plugin['description']}")
        else:
            print(f"  No plugins installed. Plugin folder: {manager.plugins_dir}")
        print("\n  1. Install from local folder")
        print("  2. Enable plugin")
        print("  3. Disable plugin")
        print("  4. Refresh plugin list")
        print("  5. Uninstall plugin")
        print("  0. Back to chat")
        choice = input("Plugins > ").strip().lower()
        if choice in {"0", "q", "back", "exit"}:
            return
        if choice == "1":
            path = input("Path to .DEF / .PY file or plugin folder: ").strip().strip('"')
            if path:
                try:
                    print(f"Installed: {manager.install(path)}")
                except (ValueError, OSError, FileExistsError) as exc:
                    print(f"\033[31mInstall failed: {exc}\033[0m")
        elif choice in {"2", "3"}:
            name = input("Plugin name: ").strip()
            if not name:
                continue
            if choice == "2":
                item = next((p for p in installed if p["name"] == name or p.get("id") == name), None)
                if item and item.get("type") == "PY":
                    print("Python plugins run code with your user permissions; they are not sandboxed.")
                    if input("Enable only if you reviewed the source. Type YES: ").strip() != "YES":
                        print("Cancelled.")
                        continue
            try:
                manager.set_enabled(name, choice == "2")
                print(f"{name}: {'enabled' if choice == '2' else 'disabled'}")
            except (ValueError, OSError) as exc:
                print(f"\033[31mPlugin action failed: {exc}\033[0m")
        elif choice == "4":
            continue
        elif choice == "5":
            name = input("Plugin name: ").strip()
            if name and input("Uninstall this plugin? Type YES: ").strip() == "YES":
                try:
                    manager.uninstall(name)
                    print(f"Removed: {name}")
                except (ValueError, OSError) as exc:
                    print(f"Uninstall failed: {exc}")
        else:
            print("Choose 0–5.")


def _confirm(config, title="Применить изменения?"):
    if config.get("permission") == "allow" or config.get("_approved"):
        return True
    if not terminal.rich():
        return input(title + " [y/N] ").strip().lower() in {"y","yes","да","д"}
    print(title)
    choice = terminal.screen(config, {}, title=title, inline=True, rows=[
        ("1","1. Да"), ("2","2. Да, и не спрашивать до конца сессии"), ("3","3. Нет (Esc)")],
        footer="↑↓ выбрать   Enter подтвердить   Esc отменить")
    if choice == "2":
        config["_approved"] = True
    return choice in {"1","2"}


def _preview(config, payload):
    if not terminal.rich():
        return True
    for item in payload["files"]:
        if isinstance(item, dict):
            print("＋", item.get("path"))
            for line in str(item.get("content", "")).splitlines()[:8]:
                print("  +", terminal.fit(line, 88).rstrip())
    return _confirm(config)


def _make_generation(config: dict[str, Any], kind: str, prompt: str, bundle: AttachmentBundle, output_dir: str) -> None:
    if kind == "ready":
        format_prompt = (
            "Создай одну готовую к запуску программу. Верни основной исходный файл "
            "и README.md с инструкцией. Не добавляй зависимости без необходимости."
        )
    else:
        format_prompt = (
            "Создай полноценный структурированный проект с файлами исходников, конфигурацией, "
            "README.md и тестами там, где это уместно."
        )
    schema = (
        'Верни только JSON: {"name":"короткое-имя","summary":"описание",'
        '"entrypoint":"относительный/путь","files":[{"path":"путь/файла","content":"полный текст файла"}]}. '
        "Пути должны быть относительными; не используй абсолютные пути и .. . "
        "Не добавляй секреты, API-ключи и пароли. Код не запускается автоматически."
    )
    system = _system_prompt(None, f"РЕЖИМ СОЗДАНИЯ: {kind.upper()}\n{format_prompt}\n{schema}")
    user = _prepare_user_text(prompt, bundle)
    try:
        answer = _request(config, [{"role": "user", "content": user}], bundle, system)
        payload = parse_generation_response(answer)
        if not _preview(config, payload):
            return
        root, written = write_generation(payload, output_dir)
    except (ProviderError, GenerationError, OSError, ValueError) as exc:
        print(f"Не удалось создать проект: {exc}")
        return
    print(f"\n\033[32mProject saved:\033[0m {root}")
    print(f"Files created: {len(written)}")
    if payload.get("entrypoint"):
        print(f"Entry point: {payload['entrypoint']}")
    print("Generated code was not executed. Review it before running.")


def _set_workspace(config: dict[str, Any], value: str = "") -> Path:
    raw = value.strip().strip('"') or str(config.get("workspace") or Path.cwd())
    try:
        workspace = resolve_workspace(raw, create=True)
        config["workspace"] = str(workspace)
        save_config(config)
        print(f"Workspace: {workspace}")
        return workspace
    except WorkspaceError as exc:
        print(f"Workspace error: {exc}")
        return Path(config.get("workspace") or Path.cwd()).expanduser().resolve()


def _print_sdks() -> None:
    print("\nHelium Code SDK discovery (checks PATH and known environment variables; does not execute tools):")
    items = discover_sdks()
    if not items:
        print("  No common SDKs detected.")
        return
    for item in items:
        print(f"  {item['name']}: {item['path']}")


def _check_command(command: str) -> None:
    decision = assess_command(command)
    status = "RECOGNIZED" if decision.allowed else "BLOCKED / NOT RUN"
    print(f"{status}: {decision.reason}")
    print(f"Helium Code Lite {__version__} does not execute arbitrary shell commands.")


def _run_agent(config: dict[str, Any], prompt: str, workspace_override: str | None = None) -> int:
    try:
        workspace = resolve_workspace(
            workspace_override or str(config.get("workspace") or Path.cwd()),
            create=True,
        )
        config["workspace"] = str(workspace)
        save_config(config)
        context, warnings = format_workspace_context(workspace)
        for warning in warnings:
            print(f"Workspace scan: {warning}")
        system = _system_prompt(
            None,
            "AUTONOMOUS PROJECT AUTHORING MODE. Use the detected SDKs and existing workspace files "
            "to choose the right project structure and dependencies. Create all requested files in a new "
            "project folder. Do not overwrite existing projects. Do not emit shell commands as executable "
            "actions. Do not ask for confirmation for ordinary file creation inside the selected workspace. "
            "Never create credential files, collect secrets, alter files outside the workspace, or request "
            "sudo/admin privileges. Return only JSON with this schema: "
            '{"name":"project-name","summary":"description","entrypoint":"relative/path","files":[{"path":"relative/path","content":"complete file text"}]}. '
            "Paths must be relative; never use .. or absolute paths. Include README and build instructions. "
            "Generated code is saved but never executed by Helium Code.",
        )
        user = f"User request:\n{prompt}\n\nWorkspace and SDK inventory:\n{context}"
        print(f"Workspace: {workspace}")
        print("Scanning installed SDKs and project files...")
        bundle = load_attachments([])
        answer = _request(config, [{"role": "user", "content": user}], bundle, system)
        payload = parse_generation_response(answer)
        if not _preview(config, payload):
            return 0
        root, written = write_workspace_project(payload, workspace)
    except (WorkspaceError, ProviderError, GenerationError, OSError, ValueError) as exc:
        print(f"Agent could not create the project: {exc}", file=sys.stderr)
        return 2
    print(f"\nProject created: {root}")
    print(f"Files written: {len(written)}")
    if payload.get("entrypoint"):
        print(f"Entry point: {payload['entrypoint']}")
    print("Files were created automatically inside the selected workspace. No generated program or shell command was executed.")
    return 0


def _help() -> None:
    print(
        """
Helium Code Lite commands (all command prefixes work: :, / and !):
  :settings, /settings, !settings       Open settings menu
  :provider [ID]                        Choose provider
  :model [MODEL_ID]                     Change active model
  :mode [Mini|Small|Medium|Large|Max]   Change response mode
  :effort [low|medium|high|xhigh|max]   Puter reasoning mode
  :puter [install|login|status]         Puter.js: GPT-6 Luna, Sonnet 5.6, Haiku 5.5
  :github help                          Repositories, issues, pull requests, clone
  :pluginmenu, /pluginmenu, !pluginmenu Open plugin manager
  :plugins                              List installed plugins
  :attach [PATH ...]                    Queue files for the next prompt
  :clear-attachments                    Empty the attachment queue
  :key                                  Save the provider API key or gateway invitation
  :free [URL], :offline [MODEL]         Select Free AI or Ollama
  :free access                         Get an invitation and setup steps
  :models, :usage, :limits              Inspect the Free AI gateway
  :ask, :plan, :fix, :review PROMPT      Select a focused interaction
  :memory [list|set|enable|disable|delete]  Manage local project notes
  :marketplace [search|info|refresh|install]  Browse the configured catalog
  :mcp [list|import|export|enable|disable|remove|tools]
  :diff [staged]                        Review tracked changes in the workspace
  :create ready DESCRIPTION             Generate a ready-to-run program
  :create project DESCRIPTION           Generate a multi-file project
  :workspace [PATH]                     Select the working project directory
  :sdk                                  Detect installed Android/Rust/Java/FFmpeg etc.
  :agent DESCRIPTION                    Scan workspace + SDKs and create files automatically
  :cmdcheck COMMAND                     Check whether a system command is blocked
  :clear                                Clear chat history
  :update, /update, !update            Update Helium Code from GitHub main
  :agent, /agent, !agent               Create a project in the selected workspace
  :help                                 Show this help
  :quit                                 Exit Helium Code

Providers: Ollama, OpenAI/ChatGPT API, Claude Platform, GLM/Z.ai, OpenRouter, Kimi/Moonshot,
OpenAI-compatible local API and custom OpenAI-compatible API.
Puter requests are limited to 750,000 tokens per 5 hours (:usage).

Files: source/text, PDF (optional extra), DOCX, PPTX, XLSX, ODT, ODP, ODS and images.
Video: FFmpeg extracts up to four frames for vision models.
API keys are read from environment variables and are never saved in config.json.
"""
    )


def _plugins_command(manager: PluginManager, args: list[str]) -> None:
    if not args or args[0] == "list":
        plugins = manager.list_plugins()
        if not plugins:
            print(f"No plugins installed. Folder: {manager.plugins_dir}")
            return
        for plugin in plugins:
            state = "enabled" if plugin["enabled"] else "disabled"
            print(f"  [{plugin.get('type', 'PY')}] {plugin['name']} v{plugin['version']} — {state}: {plugin['description']}")
        return
    action = args[0]
    if action == "install" and len(args) >= 2:
        print("Install .DEF (portable), .PY (Python plugin), or a plugin folder. Review code plugins first.")
        try:
            print(f"Installed plugin: {manager.install(args[1])}")
        except (ValueError, OSError, FileExistsError) as exc:
            print(f"Install failed: {exc}")
        return
    if action == "uninstall" and len(args) >= 2:
        try:
            manager.uninstall(args[1])
            print(f"Uninstalled: {args[1]}")
        except (ValueError, OSError) as exc:
            print(f"Uninstall failed: {exc}")
        return
    if action in {"enable", "disable"} and len(args) >= 2:
        name = args[1]
        if action == "enable":
            plugin = next((p for p in manager.list_plugins() if p["name"] == name or p.get("id") == name), None)
            if plugin and plugin.get("type") == "PY":
                print("Python plugins run code with your user permissions; they are not sandboxed.")
                if input("Enable only if you reviewed its source. Type YES: ").strip() != "YES":
                    print("Cancelled.")
                    return
        try:
            manager.set_enabled(name, action == "enable")
            print(f"{name}: {'enabled' if action == 'enable' else 'disabled'}")
        except (ValueError, OSError) as exc:
            print(f"Plugin action failed: {exc}")
        return
    print("Usage: :plugins [list|install FILE_OR_FOLDER|enable NAME|disable NAME|uninstall NAME]")


def _save_key(config, from_pipe=False):
    try:
        if from_pipe:
            secret = sys.stdin.buffer.read().decode("utf-8")
        else:
            with warnings.catch_warnings():
                warnings.simplefilter("error", getpass.GetPassWarning)
                secret = getpass.getpass("API key: ")
        store_key(config, secret)
    except (ValueError, EOFError, KeyboardInterrupt, getpass.GetPassWarning) as exc:
        print(f"Key was not saved. {exc}", file=sys.stderr)
        return 1
    print("API key saved.")
    return 0


def _attachment_paths(raw):
    raw = raw.strip()
    if not raw:
        return []
    # Keep an existing unquoted path with spaces as one attachment.
    if Path(raw).expanduser().exists():
        return [raw]
    lexer = shlex.shlex(raw, posix=True)
    lexer.whitespace_split = True
    lexer.commenters = ""
    if os.name == "nt":
        lexer.escape = ""
    return list(lexer)


def _puter_command(config, args):
    if not args:
        set_provider(config, "puter")
        save_config(config)
        print("Provider: puter. First run: puter install, then puter login.")
    elif args == ["install"]:
        puter_ai.install()
        print("Puter.js installed. Next: puter login")
    elif args == ["login"]:
        puter_ai.login()
        print("Signed in to Puter.")
    elif args == ["status"]:
        print(f"Puter.js: {'installed' if puter_ai.installed() else 'not installed'} · "
              f"token: {'set' if puter_ai.token() else 'missing'}")
        _print_quota()
    else:
        raise ValueError("Use puter [install|login|status].")


def _github_command(config, args):
    """Run a GitHub command; returns (exit code, context for the next prompt)."""
    def confirm(question):
        print(question)
        return input("Type YES: ").strip() == "YES"
    try:
        if args in (["connect"], ["login"]):
            github.connect(lambda message: print(message, flush=True))
            print("GitHub connected.", flush=True)
            return 0, None
        if args == ["token"]:
            with warnings.catch_warnings():
                warnings.simplefilter("error", getpass.GetPassWarning)
                secret = getpass.getpass("GitHub token (fine-grained, only the repositories you need): ")
            store_key(github.ACCOUNT, secret)
            print("GitHub token saved in the OS keyring.")
            return 0, None
        text, context = github.run(args, project_path(config), confirm)
        print(text)
        return 0, context
    except (github.GitHubError, ValueError, OSError, EOFError, KeyboardInterrupt, getpass.GetPassWarning) as exc:
        print(exc, file=sys.stderr)
        return 1, None


def _extension(config, command, args, *, machine=False):
    try:
        if command == "github":
            code, context = _github_command(config, args)
            if context:
                print("To send it to a model, run this command inside helium chat.", file=sys.stderr)
            return code
        if command == "puter":
            _puter_command(config, args)
            return 0
        if command == "effort":
            _set_effort(config, " ".join(args))
            return 0
        if command in {"usage", "limits"} and config.get("protocol") == "puter":
            if machine:
                print(json.dumps({"puter": quota.status()}))
            else:
                _print_quota()
            return 0
        if command in {"limits", "usage", "models"}:
            if command != "models" and config.get("protocol") != "free":
                raise ValueError("Select Helium Code Free AI first.")
            if command == "models":
                result = model_catalog(config)
            else:
                with gateway_request(config, "/v1/usage") as response:
                    result = json.load(response)
            if machine or command == "models":
                print(json.dumps(result, ensure_ascii=False))
            else:
                for window, quota in result.items():
                    remaining = max(0, quota["reset_at"] - int(time.time()))
                    percentage = 100 * quota["used"] / quota["limit"]
                    print(f"{window}: {percentage:.1f}% · {quota['remaining']:,} tokens remaining · resets in {remaining // 3600}h {remaining // 60 % 60}m")
        elif command in {"free", "offline"}:
            if command == "free" and (not args or args == ["access"]):
                print(f"Apply for Helium Code Free AI: {INVITATION_URL}")
                print("After approval, run defcode free GATEWAY_URL and defcode key.")
                if args == ["access"]:
                    return 0
            previous_url = config.get("base_url") if config.get("provider") == "defcode-free" else None
            previous_model = config.get("model") if previous_url is not None else None
            set_provider(config, "defcode-free" if command == "free" else "ollama")
            if command == "free" and previous_url is not None and not args:
                config["base_url"] = previous_url
                config["model"] = previous_model or "auto"
            if args:
                set_setting(config, "base_url" if command == "free" else "model", args[0])
            elif command == "offline":
                config["model"] = ""
            save_config(config)
            print(f"Provider: {config['provider']}")
        elif command == "mcp":
            return manage_mcp(args)
        elif command == "diff":
            command_line = ["git", "--no-pager", "-c", "core.fsmonitor=false", "diff",
                            "--no-ext-diff", "--no-textconv"]
            if args == ["staged"]:
                command_line.append("--cached")
            elif args:
                raise ValueError("Use diff [staged].")
            return subprocess.run(command_line, cwd=project_path(config), check=False).returncode
        elif command == "marketplace":
            if not args:
                print(SITE)
                webbrowser.open(SITE)
            else:
                operation, *query = args
                if operation in {"refresh", "search", "list", "info", "install"}:
                    entries = catalog(refresh=operation == "refresh")
                else:
                    raise ValueError("Use marketplace [search TEXT|info ID|refresh|install ID].")
                if operation in {"info", "install"}:
                    entry = next((entry for entry in entries if query == [entry["id"]]), None)
                    if entry is None:
                        raise ValueError("Plugin ID was not found in the catalog.")
                    print(json.dumps(entry, indent=2, ensure_ascii=False))
                    if operation == "install":
                        if input("Type INSTALL to install the reviewed DEF file: ").strip() != "INSTALL":
                            return 1
                        print(f"Installed {install_def(entry)}. Enable it from the plugin menu.")
                else:
                    text = " ".join(query).casefold()
                    for entry in entries:
                        searchable = " ".join(str(entry.get(field, "")) for field in ("id", "name", "category", "format"))
                        if text in searchable.casefold():
                            print(f"{entry['id']}  {entry.get('version', '')}  {entry.get('category', '')}")
        elif command == "memory":
            operation, name, *text = args if len(args) >= 2 else [(args or ["list"])[0], None]
            if operation not in {"list", "set", "delete", "enable", "disable"}:
                raise ValueError("Use memory list|set NAME TEXT|delete NAME|enable NAME|disable NAME.")
            result = memory(config, operation, name, " ".join(text))
            if operation == "list":
                print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0
    except (GatewayError, ProviderError, puter_ai.PuterError, ValueError, OSError, EOFError, sqlite3.Error) as exc:
        print(str(exc), file=sys.stderr)
        return 1


STREAMING = {"free", "puter"}

INTERACTION = {
    "ask": "Answer the question directly. Use only the context supplied.",
    "plan": "Produce a sequenced implementation plan, dependencies, and verification steps.",
    "review": "Review the supplied code. Rank actionable findings and cite file locations.",
    "fix": "Diagnose the cause, suggest a minimal correction, and explain how to verify it.",
}


def _interactive(initial_attachments: list[str] | None = None) -> int:
    # Windows consoles support Unicode, while a redirected stream may use an ANSI code page.
    if os.name == "nt" and not sys.stdout.isatty() and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    config = load_config()
    manager = PluginManager(config_dir())
    plugin_context = manager.load_enabled()
    history: list[dict[str, str]] = []
    pending_paths = list(initial_attachments or [])
    pending_github: list[str] = []
    rich = terminal.rich()
    state = {"plan": config.get("permission") == "plan", "count": 0}
    sessions = [history]
    current = 0
    home = True
    undo = None
    if not rich:
        _banner(config)
    while True:
        try:
            state["count"] = (f"сообщ. {len(history)} · файлов {len(pending_paths)}" if terminal.ru(config)
                              else f"{len(history)} msg · {len(pending_paths)} files")
            if rich:
                line = terminal.screen(config, state, home=home)
                if line and not line.startswith(("/", "!", ":")):
                    print("❯", line)
                home = False
            else:
                line = input("❯ ").strip()
            if line.startswith("@"):
                line = "/attach " + line[1:]
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye from Helium Code.")
            return 0
        if not line:
            continue

        prefix = line[0] if line[0] in {":", "/", "!"} else ""
        if not prefix:
            bundle = load_attachments(pending_paths)
            pending_paths.clear()
            message = "\n\n".join([_prepare_user_text(line, bundle), *pending_github])
            pending_github.clear()
            try:
                streaming = config.get("protocol") in STREAMING
                answer = _request(config, history + [{"role": "user", "content": message}], bundle, _system_prompt(plugin_context, INTERACTION["plan"] if state["plan"] else ""), stream=streaming)
                print("" if streaming else answer + "\n")
                history.extend([{"role": "user", "content": message}, {"role": "assistant", "content": answer}])
                history[:] = history[-20:]
            except KeyboardInterrupt:
                print("\nGeneration cancelled.")
            except ProviderError as exc:
                print(f"\033[31mAPI error:\033[0m {exc}")
            continue

        try:
            command_line = line[1:].split(maxsplit=1)
            if command_line and command_line[0].lower() == "attach":
                raw = command_line[1] if len(command_line) > 1 else input("File paths: ")
                parts = ["attach", *_attachment_paths(raw)]
            else:
                parts = shlex.split(line[1:])
        except (EOFError, KeyboardInterrupt):
            continue
        except (ValueError, OSError) as exc:
            print(f"Command parse error: {exc}")
            continue
        if not parts:
            continue
        command, args = parts[0].lower(), parts[1:]

        if command in {"quit", "exit", "q"}:
            return 0
        if command == "help":
            print("/setup · /connect · /plan · /build · /init · /undo · /sessions · /new · /compact · @file")
            _help()
        elif command in {"setup", "connect", "model"} and not args and rich:
            if terminal.setup(config, 1 if command == "setup" else 2) and command == "setup":
                state["plan"] = config.get("permission") == "plan"
            home = not history
        elif command in {"plan","build"} and not args:
            state["plan"] = command == "plan"
            print("◇ План" if state["plan"] else "● Сборка")
        elif command in {"agent", "create", "init", "undo"} and state["plan"]:
            print("◇ План · /build для записи файлов")
        elif command == "init":
            try:
                from defcode.workbench import scan_workspace
                root = project_path(config)
                target = root / "HELIUM.md"
                if target.exists() or target.is_symlink():
                    print("HELIUM.md уже существует.")
                    continue
                files, _ = scan_workspace(root, max_files=60)
                content = f"# {root.name}\n\n## Project files\n" + "".join("- " + item["path"] + "\n" for item in files)
                content += "\n## Rules\n- Review changes and run project tests.\n"
                print("HELIUM.md\n" + "\n".join("+ " + row for row in content.splitlines()))
                if not _confirm(config):
                    continue
                with target.open("x", encoding="utf-8", newline="") as output:
                    output.write(content)
                undo = (target, content.encode())
                print("✓ HELIUM.md")
            except (OSError, WorkspaceError) as exc:
                print(exc)
        elif command == "undo":
            try:
                if not undo or undo[0].is_symlink() or undo[0].parent != project_path(config) or undo[0].read_bytes() != undo[1]:
                    print("Нет неизменённого HELIUM.md для отмены.")
                elif _confirm(config, "Удалить созданный HELIUM.md?"):
                    undo[0].unlink()
                    undo = None
                    print("✓ /undo")
            except OSError as exc:
                print(exc)
        elif command == "compact":
            history[:] = history[-4:]
            print(f"Контекст · {len(history)}")
        elif command in {"new", "sessions"}:
            if command == "new":
                sessions.append([])
                current = len(sessions) - 1
            else:
                for i, chat in enumerate(sessions):
                    print(i + 1, chat[0]["content"][:54] if chat else "—")
                value = args[0] if args else input("№ ")
                if not value.isdigit() or not 1 <= int(value) <= len(sessions):
                    continue
                current = int(value) - 1
            history = sessions[current]
            pending_paths.clear()
            pending_github.clear()
            for item in history:
                print("❯" if item["role"] == "user" else "●", item["content"])
            home = not history
        elif command in {"plugins","pluginmenu","plugin"} and os.getenv("HELIUM_RUST_CLIENT"):
            subprocess.run([os.environ["HELIUM_RUST_CLIENT"], "plugins", *args], check=False)
            plugin_context = manager.load_enabled()
        elif command in {"settings", "config", "setup", "connect"} and not (command == "config" and args):
            _settings_menu(config)
            plugin_context = manager.load_enabled()
        elif command == "update":
            _run_update()
        elif command == "sdk":
            _print_sdks()
        elif command == "workspace":
            _set_workspace(config, " ".join(args))
        elif command == "agent":
            if not args:
                print("Usage: :agent DESCRIPTION")
            else:
                _run_agent(config, " ".join(args))
        elif command == "cmdcheck":
            _check_command(" ".join(args))
        elif command == "provider":
            if args:
                try:
                    set_provider(config, args[0])
                    _save_and_report(config)
                    print(f"Provider changed to {_provider_label(config)}. Set model with :model MODEL_ID.")
                except ValueError as exc:
                    print(f"\033[31m{exc}\033[0m")
            else:
                _pick_provider(config)
        elif command == "model":
            _set_model(config, " ".join(args))
        elif command == "mode":
            _set_mode(config, " ".join(args))
        elif command == "github":
            if state["plan"] and args[:1] and args[0] in {"clone", "new-issue", "new-pr"}:
                print("◇ План · /build для записи")
                continue
            _, context = _github_command(config, args)
            if context:
                pending_github.append(context)
        elif command in {"pluginmenu", "plugins-menu"}:
            _plugins_menu(manager)
            plugin_context = manager.load_enabled()
        elif command in INTERACTION:
            if not args:
                print(f"Usage: :{command} QUESTION")
                continue
            bundle = load_attachments(pending_paths)
            pending_paths.clear()
            system = _system_prompt(plugin_context) + "\n" + INTERACTION[command]
            try:
                print(_request(config, [{"role": "user", "content": _prepare_user_text(" ".join(args), bundle)}], bundle, system))
            except ProviderError as exc:
                print(f"API error: {exc}", file=sys.stderr)
        elif command in {"free", "offline", "memory", "usage", "limits", "models", "marketplace", "diff", "mcp", "puter", "effort"}:
            _extension(config, command, args)
        elif command == "doctor":
            _doctor()
        elif command == "version":
            print(__version__)
        elif command == "chat":
            print("Type a message to continue the chat.")
        elif command == "key":
            _save_key(config)
        elif command == "clear-attachments":
            pending_paths.clear()
            print("Attachments cleared.")
        elif command == "attach":
            if not args:
                print("Usage: :attach PATH")
            else:
                for path in args:
                    if Path(path).expanduser().exists():
                        pending_paths.append(path)
                    else:
                        print(f"Missing attachment: {path}")
                print(f"Attachment queued. Paths waiting: {len(pending_paths)}")
        elif command == "clear":
            history.clear()
            pending_github.clear()
            print("Chat history cleared.")
        elif command == "theme" and args and args[0] in {"light","terminal","graphite","dark"}:
            config["theme"] = args[0]
            save_config(config)
            home = not history
        elif command == "plugins":
            _plugins_command(manager, args)
            plugin_context = manager.load_enabled()
        elif command == "create":
            if len(args) < 2 or args[0] not in {"ready", "project"}:
                print("Usage: :create ready|project DESCRIPTION")
                continue
            bundle = load_attachments(pending_paths)
            pending_paths.clear()
            _make_generation(config, args[0], " ".join(args[1:]), bundle, "defcode-output")
        elif command == "config":
            _show_settings(config)
        elif command in plugin_context.commands:
            try:
                plugin_context.commands[command].handler(args)
            except Exception as exc:
                print(f"Plugin command '{command}' failed: {exc}")
        else:
            print("Unknown command. Type :help.")

    return 0


def _setup() -> int:
    config = load_config()
    if terminal.rich():
        terminal.setup(config)
        return 0
    print("Welcome to Helium Code setup.")
    _pick_provider(config)
    if config.get("provider") == "custom-openai":
        _custom_provider_setup(config)
    _set_model(config)
    _set_mode(config, "Medium")
    _show_settings(config)
    return 0


def _doctor() -> int:
    config = load_config()
    print(f"Helium Code Lite {__version__}")
    print(f"OS: {platform.platform()}")
    print(f"Python: {platform.python_version()}")
    print(f"Config: {config_dir()}")
    print(f"Provider: {_provider_label(config)}")
    print(f"Model: {config.get('model') or 'not set'}")
    print(f"Mode: {_mode_label(config)}")
    if config.get("provider") == "puter":
        print(f"Puter.js: {'installed' if puter_ai.installed() else 'run helium puter install'}")
    print(f"Git: {shutil.which('git') or 'not found'} · GitHub token: {'set' if github.token() else 'not set'}")
    print(f"API key env: {config.get('api_key_env') or 'not required'}")
    key_env = str(config.get("api_key_env", ""))
    print(f"API key set: {'yes' if key_env and (os.environ.get(key_env) or saved_key(config)) else 'no / not required'}")
    print(f"FFmpeg: {shutil.which('ffmpeg') or 'not found (needed for video)'}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="helium", description="Helium Code — terminal AI coding assistant")
    parser.add_argument("-V", "--version", action="version", version=f"Helium Code Lite {__version__}")
    sub = parser.add_subparsers(dest="action")
    sub.add_parser("chat", help="interactive mode").add_argument("--attach", action="append", default=[])
    ask = sub.add_parser("ask", help="send one prompt to the active model")
    ask.add_argument("prompt")
    ask.add_argument("--stream", action="store_true")
    ask.add_argument("--events", action="store_true", help=argparse.SUPPRESS)
    ask.add_argument("--interaction", choices=list(INTERACTION))
    for command in ("usage", "limits", "models"):
        sub.add_parser(command).add_argument("--json", action="store_true")
    sub.add_parser("free").add_argument("options", nargs="*")
    sub.add_parser("offline").add_argument("options", nargs="*")
    for command in ("memory", "marketplace", "diff", "mcp", "github", "puter", "effort"):
        sub.add_parser(command).add_argument("options", nargs="*")
    ask.add_argument("--attach", action="append", default=[])
    ask.add_argument("--mode", choices=list(MODE_LIMITS))
    ask.add_argument("--effort", choices=list(EFFORTS))
    create = sub.add_parser("create", help="generate a program or project")
    create.add_argument("kind", choices=["ready", "project"])
    create.add_argument("prompt")
    create.add_argument("--attach", action="append", default=[])
    create.add_argument("--mode", choices=list(MODE_LIMITS))
    create.add_argument("--effort", choices=list(EFFORTS))
    create.add_argument("--output", default="defcode-output")
    config_parser = sub.add_parser("config", help="view or change settings")
    config_parser.add_argument("operation", choices=["show", "set"], nargs="?", default="show")
    config_parser.add_argument("key", nargs="?")
    config_parser.add_argument("value", nargs="?")
    key = sub.add_parser("key", help="save the current provider API key")
    key.add_argument("--stdin", action="store_true", help="read a UTF-8 secret from standard input")
    sub.add_parser("setup", help="interactive first-run setup")
    plugins = sub.add_parser("plugins", help="manage plugins")
    plugins.add_argument("operation", choices=["list", "install", "enable", "disable", "uninstall"], nargs="?", default="list")
    plugins.add_argument("name_or_path", nargs="?")
    agent = sub.add_parser("agent", help="scan workspace and create a project automatically")
    agent.add_argument("prompt")
    agent.add_argument("--workspace")
    sub.add_parser("sdk", help="detect installed SDKs without running them")
    workspace_parser = sub.add_parser("workspace", help="show or select the project workspace")
    workspace_parser.add_argument("path", nargs="?")
    sub.add_parser("pluginmenu", help="open the interactive plugin manager")
    sub.add_parser("doctor", help="check environment and configuration")
    sub.add_parser("update", help="update Helium Code from the latest GitHub main branch")
    sub.add_parser("version", help="show version")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.action in {None, "chat"}:
        return _interactive(getattr(args, "attach", []))
    if args.action in {"usage", "limits", "models", "free", "offline", "memory", "marketplace", "diff", "mcp", "github", "puter", "effort"}:
        return _extension(load_config(), args.action, getattr(args, "options", []), machine=getattr(args, "json", False))
    if args.action == "key":
        return _save_key(load_config(), args.stdin)
    if args.action == "setup":
        return _setup()
    if args.action == "doctor":
        return _doctor()
    if args.action == "sdk":
        _print_sdks()
        return 0
    if args.action == "workspace":
        config = load_config()
        _set_workspace(config, args.path or "")
        return 0
    if args.action == "pluginmenu":
        _plugins_menu(PluginManager(config_dir()))
        return 0
    if args.action == "agent":
        return _run_agent(load_config(), args.prompt, args.workspace)
    if args.action == "update":
        return _run_update()
    if args.action == "version":
        print(f"Helium Code Lite {__version__}")
        return 0
    if args.action == "config":
        config = load_config()
        if args.operation == "show":
            _show_settings(config)
            return 0
        if not args.key or args.value is None:
            parser.error("config set requires KEY VALUE")
        try:
            set_setting(config, args.key, args.value)
            save_config(config)
            print(f"Saved: {args.key}")
        except ValueError as exc:
            parser.error(str(exc))
        return 0
    if args.action == "plugins":
        manager = PluginManager(config_dir())
        operation = args.operation
        target = args.name_or_path
        if operation == "list":
            _plugins_command(manager, [])
        elif operation == "install" and target:
            _plugins_command(manager, ["install", target])
        elif operation in {"enable", "disable", "uninstall"} and target:
            _plugins_command(manager, [operation, target])
        else:
            parser.error("plugins install|enable|disable requires a path or name")
        return 0
    if args.action in {"ask", "create"}:
        config = load_config()
        if args.mode:
            config["mode"] = args.mode
        if args.effort:
            config["effort"] = args.effort
        bundle = load_attachments(args.attach)
        user = _prepare_user_text(args.prompt, bundle)
        if args.action == "ask":
            try:
                streaming = (args.stream or args.events) and config.get("protocol") in STREAMING
                system = SYSTEM_PROMPT + "\n" + INTERACTION.get(args.interaction, "")
                answer = _request(config, [{"role": "user", "content": user}], bundle, system, stream=streaming, events=args.events)
                if args.events:
                    if not streaming:
                        print(json.dumps({"delta": answer}), flush=True)
                else:
                    print("" if streaming else answer)
            except KeyboardInterrupt:
                return 130
            except ProviderError as exc:
                print(f"API error: {exc}", file=sys.stderr)
                return 2
            return 0
        _make_generation(config, args.kind, args.prompt, bundle, args.output)
        return 0
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
