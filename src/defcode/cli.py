"""DefCode terminal interface with interactive settings and command aliases."""

from __future__ import annotations

import argparse
import os
import platform
import shlex
import shutil
import sys
from typing import Any

from defcode import __version__
from defcode.attachments import AttachmentBundle, load_attachments
from defcode.config import MODE_LIMITS, PROVIDER_PRESETS, config_dir, load_config, save_config, set_provider, set_setting
from defcode.generation import GenerationError, parse_generation_response, write_generation
from defcode.plugins import PluginManager
from defcode.providers import ProviderError, complete
from defcode.update import UpdateError, update_defcode

SYSTEM_PROMPT = (
    "Ты DefCode — помощник по разработке ПО. Отвечай на языке пользователя. "
    "Помогай проектировать, писать, объяснять и исправлять программы. "
    "Не утверждай, что код запущен или протестирован, если этого не было. "
    "Не запускай сгенерированные файлы автоматически. "
    "Не добавляй скрытые функции, сбор секретов, разрушительные действия или сетевую активность без явного запроса."
)


def _banner() -> None:
    print()
    print("\033[1;36m  DefCode\033[0m")
    print(f"  Terminal AI coding assistant · v{__version__}")
    print("  Type :help for commands · :settings for setup · :quit to exit")
    print("  ----------------------------------------------------------")


def _warn_bundle(bundle: AttachmentBundle) -> None:
    for warning in bundle.warnings:
        print(f"Warning: {warning}")


def _system_prompt(plugin_context: Any, suffix: str = "") -> str:
    additions = "\n".join(plugin_context.system_additions) if plugin_context else ""
    return "\n\n".join(part for part in (SYSTEM_PROMPT, additions, suffix) if part)


def _prepare_user_text(question: str, bundle: AttachmentBundle) -> str:
    if bundle.text:
        return f"{question}\n\nСодержимое приложенных файлов:\n{bundle.text}"
    return question


def _request(config: dict[str, Any], messages: list[dict[str, str]], bundle: AttachmentBundle, system: str) -> str:
    _warn_bundle(bundle)
    print("\033[90mDefCode is thinking...\033[0m\n")
    return complete(config, messages, system, bundle.images)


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
    print("\n\033[1mDefCode settings\033[0m")
    print(f"  Provider : {_provider_label(config)}")
    print(f"  Model    : {config.get('model') or '(not selected)'}")
    print(f"  Mode     : {config.get('mode', 'Medium')}")
    print(f"  API URL  : {config.get('base_url', '')}")
    print(f"  Key env  : {config.get('api_key_env') or '(not required)'}")
    print(f"  Timeout  : {config.get('timeout', 180)} sec")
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


def _set_mode(config: dict[str, Any], value: str = "") -> None:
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
    print("\n\033[1mAdd custom API provider\033[0m")
    print("  1. OpenAI-compatible Chat Completions")
    print("  2. Anthropic-compatible Messages API")
    choice = input("Protocol [1]: ").strip() or "1"
    if choice not in {"1", "2"}:
        print("Cancelled: choose 1 or 2.")
        return
    protocol = "openai" if choice == "1" else "anthropic"
    provider = "custom-openai" if choice == "1" else "custom-anthropic"
    name = input("Provider name [Custom API]: ").strip() or "Custom API"
    default_url = "http://localhost:1234/v1" if protocol == "openai" else "https://api.example.com"
    base_url = input(f"Base URL [{default_url}]: ").strip() or default_url
    env_default = "CUSTOM_API_KEY"
    key_env = input(f"Environment variable for API key [{env_default}]: ").strip() or env_default
    model = input("Default model ID (optional): ").strip()
    try:
        set_provider(config, provider)
        set_setting(config, "base_url", base_url)
        set_setting(config, "api_key_env", key_env)
        set_setting(config, "protocol", protocol)
        config["custom_provider_name"] = name
        if model:
            config["model"] = model
        _save_and_report(config)
        print(f"Custom provider '{name}' is active.")
        print(f"Set your API key in the OS environment variable: {key_env}")
    except ValueError as exc:
        print(f"\033[31m{exc}\033[0m")


def _settings_menu(config: dict[str, Any]) -> None:
    while True:
        print("\n\033[1mDefCode · Settings\033[0m")
        print(f"  Active: {_provider_label(config)} · {config.get('model') or 'no model'} · {config.get('mode')}")
        print("  1. Change provider")
        print("  2. Change model")
        print("  3. Change mode")
        print("  4. Add custom API provider")
        print("  5. Set request timeout")
        print("  6. View current settings")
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
        else:
            print("Choose 0–6.")


def _plugins_menu(manager: PluginManager) -> None:
    while True:
        print("\n\033[1mDefCode · Plugin manager\033[0m")
        installed = manager.list_plugins()
        if installed:
            for plugin in installed:
                state = "\033[32mON\033[0m" if plugin["enabled"] else "OFF"
                print(f"  • {plugin['name']} v{plugin['version']} [{state}] — {plugin['description']}")
        else:
            print(f"  No plugins installed. Plugin folder: {manager.plugins_dir}")
        print("\n  1. Install from local folder")
        print("  2. Enable plugin")
        print("  3. Disable plugin")
        print("  4. Refresh plugin list")
        print("  0. Back to chat")
        choice = input("Plugins > ").strip().lower()
        if choice in {"0", "q", "back", "exit"}:
            return
        if choice == "1":
            path = input("Path to plugin folder: ").strip().strip('"')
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
                print("Plugins run Python code with your user permissions; they are not sandboxed.")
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
        else:
            print("Choose 0–4.")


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
        root, written = write_generation(payload, output_dir)
    except (ProviderError, GenerationError, OSError, ValueError) as exc:
        print(f"Не удалось создать проект: {exc}")
        return
    print(f"\n\033[32mProject saved:\033[0m {root}")
    print(f"Files created: {len(written)}")
    if payload.get("entrypoint"):
        print(f"Entry point: {payload['entrypoint']}")
    print("Generated code was not executed. Review it before running.")


def _help() -> None:
    print(
        """
DefCode commands (all command prefixes work: :, / and !):
  :settings, /settings, !settings       Open settings menu
  :provider [ID]                        Choose provider
  :model [MODEL_ID]                     Change active model
  :mode [Mini|Small|Medium|Large|Max]   Change response mode
  :pluginmenu, /pluginmenu, !pluginmenu Open plugin manager
  :plugins                              List installed plugins
  :attach PATH                          Attach file/folder to next prompt
  :create ready DESCRIPTION             Generate a ready-to-run program
  :create project DESCRIPTION           Generate a multi-file project
  :clear                                Clear chat history
  :update, /update, !update            Update DefCode from GitHub main
  :help                                 Show this help
  :quit                                 Exit DefCode

Providers: Ollama, OpenAI, Claude Platform, GLM/Z.ai, OpenRouter, Kimi/Moonshot,
OpenAI-compatible local API, custom OpenAI-compatible or Anthropic-compatible API.

Files: source/text, PDF (optional extra), DOCX, PPTX, XLSX and images.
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
            print(f"  {plugin['name']} v{plugin['version']} — {state}: {plugin['description']}")
        return
    action = args[0]
    if action == "install" and len(args) >= 2:
        print("Install from a local folder only. Review plugin source first.")
        try:
            print(f"Installed plugin: {manager.install(args[1])}")
        except (ValueError, OSError, FileExistsError) as exc:
            print(f"Install failed: {exc}")
        return
    if action in {"enable", "disable"} and len(args) >= 2:
        name = args[1]
        if action == "enable":
            print("Plugins run Python code with your user permissions; they are not sandboxed.")
            if input("Enable only if you reviewed its source. Type YES: ").strip() != "YES":
                print("Cancelled.")
                return
        try:
            manager.set_enabled(name, action == "enable")
            print(f"{name}: {'enabled' if action == 'enable' else 'disabled'}")
        except (ValueError, OSError) as exc:
            print(f"Plugin action failed: {exc}")
        return
    print("Usage: :plugins [list|install FOLDER|enable NAME|disable NAME]")


def _interactive(initial_attachments: list[str] | None = None) -> int:
    config = load_config()
    manager = PluginManager(config_dir())
    plugin_context = manager.load_enabled()
    history: list[dict[str, str]] = []
    pending_paths = list(initial_attachments or [])
    _banner()
    print(f"  {_provider_label(config)}  |  {config.get('model') or 'model not set'}  |  Mode {config.get('mode')}")
    while True:
        try:
            line = input("\n\033[1;32mDefCode › \033[0m").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye from DefCode.")
            return 0
        if not line:
            continue

        prefix = line[0] if line[0] in {":", "/", "!"} else ""
        if not prefix:
            bundle = load_attachments(pending_paths)
            pending_paths.clear()
            message = _prepare_user_text(line, bundle)
            try:
                answer = _request(config, history + [{"role": "user", "content": message}], bundle, _system_prompt(plugin_context))
                print(answer + "\n")
                history.extend([{"role": "user", "content": message}, {"role": "assistant", "content": answer}])
                history[:] = history[-20:]
            except ProviderError as exc:
                print(f"\033[31mAPI error:\033[0m {exc}")
            continue

        try:
            parts = shlex.split(line[1:])
        except ValueError as exc:
            print(f"Command parse error: {exc}")
            continue
        if not parts:
            continue
        command, args = parts[0].lower(), parts[1:]

        if command in {"quit", "exit", "q"}:
            return 0
        if command == "help":
            _help()
        elif command in {"settings", "config"} and not (command == "config" and args):
            _settings_menu(config)
            plugin_context = manager.load_enabled()
        elif command == "update":
            _run_update()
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
        elif command in {"pluginmenu", "plugins-menu"}:
            _plugins_menu(manager)
            plugin_context = manager.load_enabled()
        elif command == "attach":
            if not args:
                print("Usage: :attach PATH")
            else:
                pending_paths.extend(args)
                print(f"Attachment queued. Paths waiting: {len(pending_paths)}")
        elif command == "clear":
            history.clear()
            print("Chat history cleared.")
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
    print("Welcome to DefCode setup.")
    _pick_provider(config)
    if config.get("provider") in {"custom-openai", "custom-anthropic"}:
        _custom_provider_setup(config)
    _set_model(config)
    _set_mode(config, "Medium")
    _show_settings(config)
    return 0


def _doctor() -> int:
    config = load_config()
    print(f"DefCode {__version__}")
    print(f"OS: {platform.platform()}")
    print(f"Python: {platform.python_version()}")
    print(f"Config: {config_dir()}")
    print(f"Provider: {_provider_label(config)}")
    print(f"Model: {config.get('model') or 'not set'}")
    print(f"Mode: {config.get('mode')}")
    print(f"API key env: {config.get('api_key_env') or 'not required'}")
    key_env = str(config.get("api_key_env", ""))
    print(f"API key set: {'yes' if key_env and os.environ.get(key_env) else 'no / not required'}")
    print(f"FFmpeg: {shutil.which('ffmpeg') or 'not found (needed for video)'}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="defcode", description="DefCode — terminal AI coding assistant")
    sub = parser.add_subparsers(dest="action")
    sub.add_parser("chat", help="interactive mode").add_argument("--attach", action="append", default=[])
    ask = sub.add_parser("ask", help="send one prompt to the active model")
    ask.add_argument("prompt")
    ask.add_argument("--attach", action="append", default=[])
    ask.add_argument("--mode", choices=list(MODE_LIMITS))
    create = sub.add_parser("create", help="generate a program or project")
    create.add_argument("kind", choices=["ready", "project"])
    create.add_argument("prompt")
    create.add_argument("--attach", action="append", default=[])
    create.add_argument("--mode", choices=list(MODE_LIMITS))
    create.add_argument("--output", default="defcode-output")
    config_parser = sub.add_parser("config", help="view or change settings")
    config_parser.add_argument("operation", choices=["show", "set"], nargs="?", default="show")
    config_parser.add_argument("key", nargs="?")
    config_parser.add_argument("value", nargs="?")
    sub.add_parser("setup", help="interactive first-run setup")
    plugins = sub.add_parser("plugins", help="manage plugins")
    plugins.add_argument("operation", choices=["list", "install", "enable", "disable"], nargs="?", default="list")
    plugins.add_argument("name_or_path", nargs="?")
    sub.add_parser("doctor", help="check environment and configuration")
    sub.add_parser("update", help="update DefCode from the latest GitHub main branch")
    sub.add_parser("version", help="show version")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.action in {None, "chat"}:
        return _interactive(getattr(args, "attach", []))
    if args.action == "setup":
        return _setup()
    if args.action == "doctor":
        return _doctor()
    if args.action == "update":
        return _run_update()
    if args.action == "version":
        print(f"DefCode {__version__}")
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
        elif operation in {"enable", "disable"} and target:
            _plugins_command(manager, [operation, target])
        else:
            parser.error("plugins install|enable|disable requires a path or name")
        return 0
    if args.action in {"ask", "create"}:
        config = load_config()
        if args.mode:
            config["mode"] = args.mode
        bundle = load_attachments(args.attach)
        user = _prepare_user_text(args.prompt, bundle)
        if args.action == "ask":
            try:
                print(_request(config, [{"role": "user", "content": user}], bundle, SYSTEM_PROMPT))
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
